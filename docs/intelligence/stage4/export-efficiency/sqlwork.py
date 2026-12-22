"""Secondary SQLite diagnostic. Count VM instructions, never time instrumented runs."""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "throughput")]

SAMPLES = ((100, "csv", "all"), (2000, "json", "all"), (100, "json", "revisions"))
ORDERS = ("descending", "ascending", "shuffled")


def arranged(order, rows):
    if order == "descending":
        return reversed(rows)
    rows = list(rows)
    if order == "shuffled":
        Random(3267).shuffle(rows)
    return rows


def observe(order):
    from sqlalchemy import event
    import measure

    stats = []
    trace, exercise = measure.trace, measure.exercise

    def sample(client, keys, dataset, serial, spec):
        def monitored(engine):
            # Validate physical insertion order before attaching measurement hooks.
            with engine.connect() as db:
                ids = db.exec_driver_sql(
                    "SELECT id FROM extracted_records WHERE dataset_id=? ORDER BY rowid", (dataset,)
                ).scalars().all()
                assert ids == list(arranged(order, sorted(ids))) and len(ids) == spec[0]
            outer, exporter, untrace = trace(engine)
            source = str(Path.cwd() / "app" / "extraction" / "exporter.py")
            steps = Counter()

            @event.listens_for(engine, "before_cursor_execute")
            def attach(conn, cursor, statement, args, context, many):
                frame = sys._getframe(1)
                while frame and frame.f_code.co_filename != source:
                    frame = frame.f_back
                category = "other"
                if "extracted_records" in statement:
                    category = "tail" if "EXISTS" in statement else "page"

                def tick():
                    steps[category] += 1
                    return 0

                conn.connection.driver_connection.set_progress_handler(tick if frame else None, 1)

            @event.listens_for(engine, "checkin")
            def clear(db, _):
                if db is not None:
                    db.set_progress_handler(None, 1)

            def stop():
                untrace()
                event.remove(engine, "before_cursor_execute", attach)
                event.remove(engine, "checkin", clear)
                stats.append(steps)

            return outer, exporter, stop

        measure.trace = monitored
        outcome = exercise(client, keys, dataset, serial, spec)
        outcome["steps"] = stats.pop()
        return outcome

    # The direct fixture uses reversed(records) exactly once, to set insert order.
    # Leave all application calls and grading logic untouched.
    measure.reversed = lambda rows: arranged(order, rows)
    measure.CASES = SAMPLES
    measure.exercise = sample
    measure.observe()


def trial(sha, order):
    from run import ENVIRONMENT, git

    tree = git("rev-parse", sha + ":backend/app").decode().strip()
    archive = git("archive", sha + ":backend", "app")
    with tempfile.TemporaryDirectory() as temp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as members:
            members.extractall(temp, filter="data")
        proc = subprocess.run(
            [sys.executable, "-IB", __file__, "--observe", order], cwd=temp, text=True, capture_output=True,
            timeout=240, env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ},
        )
        if proc.returncode:
            print([line.strip() for line in proc.stderr.splitlines() if line.strip().startswith('File "')][-6:])
            raise RuntimeError(f"Fixture failed at {sha[:7]} {order}")
        return dict(sha=sha, app=tree, order=order, data=json.loads(proc.stdout))


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    if len(sys.argv) == 3 and sys.argv[1] == "--observe" and sys.argv[2] in ORDERS:
        observe(sys.argv[2])
        return
    from run import git

    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("revisions", nargs="+")
    args = cli.parse_args()
    versions = [git("rev-parse", "--verify", "--end-of-options", rev + "^{commit}").decode().strip()
                for rev in args.revisions]
    with args.output.open("x") as log:
        for i, order in enumerate(ORDERS):
            for revision in versions[::(-1 if i % 2 else 1)]:
                row = trial(revision, order)
                print(json.dumps(row, separators=(",", ":"), allow_nan=False), file=log, flush=True)
                print(revision[:7], order, "observed", flush=True)


if __name__ == "__main__":
    main()
