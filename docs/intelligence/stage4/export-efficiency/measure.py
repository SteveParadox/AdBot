"""Direct exports and interruption replays from immutable archives on disposable SQLite."""
import argparse
import asyncio
from collections import Counter
import csv
from hashlib import sha256
import io
import json
import logging
import os
from pathlib import Path
import resource
import secrets
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
OTHER = HERE.parent / "throughput"
BASE = "2649b5c2aee6506b517ee066173e5b4e7f41775c"
CASES = (
    *((n, "json", "all") for n in [0, 1, 99, 100, 101, 200, 201, 2000]),
    (100, "csv", "all"), (501, "csv", "all"),
    (201, "json", "sorted"), (201, "json", "empty"), (5, "json", "revisions"),
)


def trace(engine):
    """Count SQL statements without retaining text, arguments or credentials."""
    from sqlalchemy import event

    lock = threading.Lock()
    all_calls, export_calls = Counter(), Counter()
    source = str(Path.cwd() / "app" / "extraction" / "exporter.py")

    @event.listens_for(engine, "before_cursor_execute")
    def count(conn, cursor, statement, args, context, many):
        frame = sys._getframe(1)
        while frame and frame.f_code.co_filename != source:
            frame = frame.f_back
        verb = statement.split(None, 1)[0].upper()
        key = verb if verb in {"SELECT", "UPDATE", "INSERT", "SAVEPOINT", "RELEASE", "DELETE"} else "other"
        with lock:
            all_calls[key] += 1
            if frame:
                export_calls[key] += 1

    def stop():
        event.remove(engine, "before_cursor_execute", count)
    return all_calls, export_calls, stop


def exercise(client, keys, dataset, serial, spec):
    from sqlalchemy import insert, select
    from app import jobs, worker
    from app.db import (
        DatasetExport, ExtractedRecord, Job, Lease, NetworkAssignment, RecordRevision, engine, transaction,
    )
    from app.extraction.exporter import checked_snapshot
    from fixtures import auth, inventory

    path = f"/api/extraction/datasets/{dataset}/exports"
    count, kind, profile = spec
    data = inventory(serial, count)
    records = [
        dict(id=f"{serial:02d}-{i:06d}", dataset_id=dataset, data=row, original=row, provenance={},
             identity=sha256(row["code"].encode()).hexdigest(), content_hash=sha256(json.dumps(row).encode()).hexdigest(),
             validation_status="valid") for i, row in enumerate(data)
    ]
    request = dict(format=kind)
    with transaction() as db:
        if records:
            # Deliberately insert in reverse order so the promised cursor matters.
            db.execute(insert(ExtractedRecord), list(reversed(records)))
        if profile == "revisions":
            db.execute(insert(RecordRevision), [dict(record_id=r["id"], number=n, data={"v": n}, provenance={})
                                               for r in records for n in (2, 1)])
            request.update(include_revisions=True)
        if profile == "sorted":
            request.update(query={"sort": [{"field": "code", "direction": "desc"}], "limit": 100})
            data = sorted(data, key=lambda item: item["code"], reverse=True)[:100]
        if profile == "empty":
            request.update(query={"filters": [{"field": "code", "op": "eq", "value": "absent"}]})
            data = []
    reply = client.post(path, json=request, headers=auth(keys[0]))
    assert reply.status_code == 201
    identifier = reply.json()["job_id"]
    total, exporter, stop = trace(engine)
    try:
        wall, cpu = time.monotonic(), time.process_time()
        pair = jobs.claim()
        assert pair and pair[0] == identifier
        asyncio.run(worker.execute(*pair))
        elapsed, consumed = time.monotonic() - wall, time.process_time() - cpu
    finally:
        stop()
    target = f"/api/extraction/exports/{identifier}/download"
    read = client.get(target, headers=auth(keys[0]))
    other = client.get(target, headers=auth(keys[1]))
    result, revisions = [], None
    if read.status_code == 200:
        if kind == "csv":
            result = list(csv.DictReader(io.StringIO(read.text)))
        else:
            rows = read.json()["records"]
            result = [row["data"] for row in rows]
            if profile == "revisions":
                revisions = [[(r["number"], r["data"]["v"]) for r in row["revisions"]] for row in rows]
    with transaction() as db:
        job = db.get(Job, identifier)
        file = db.get(DatasetExport, identifier)
        live = db.scalar(select(Lease).where(Lease.expires_at > time.time()).limit(1))
        active = db.scalar(select(NetworkAssignment).where(NetworkAssignment.active).limit(1))
        names = {n for n in db.scalars(select(DatasetExport.filename)) if n}
        physical = {p.name for p in Path("out/exports").glob("*")}
        actual = [r["code"] for r in result]
        return dict(case=spec, expected=len(data), returned=len(result), unique=len(set(actual)),
                    ordered=result == data, revisions=revisions is None or revisions == [[(1, 1), (2, 2)]] * count,
                    recorded=file.rows, saved=file.bytes, downloaded=len(read.content),
                    receipt=bool(checked_snapshot(job, file)), state=job.status,
                    owner=read.status_code, other=other.status_code,
                    released=not (job.lease_until or live or active), files=physical == names and len(names) == serial,
                    calls=total, exporter=exporter, wall_s=elapsed, cpu_s=consumed,
                    peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def observe():
    if {p.name for p in Path.cwd().iterdir()} != {"app"}:
        raise RuntimeError("Use an isolated application archive")
    sys.path[:0] = [str(Path.cwd()), str(OTHER)]
    logging.disable(logging.CRITICAL)
    keys = [secrets.token_urlsafe(32) for _ in range(2)]
    os.environ.update(
        ADBOT_API_KEYS=",".join(keys), ADBOT_DATABASE_URL="sqlite:///jobs.db", ADBOT_REDIS_URL="",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_MEMORY_ENABLED="false", ADBOT_AGENT_MEMORY_ENABLED="false", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "out"), ADBOT_MAX_CONCURRENCY="1", ADBOT_MAX_BROWSER_SESSIONS="1",
        ADBOT_MAX_IO_THREADS="4")
    from fastapi.testclient import TestClient
    from app.db import Base, Website, engine, transaction
    from app.main import app
    from fixtures import auth

    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        with transaction() as db:
            site = Website(owner=sha256(keys[0].encode()).hexdigest(), name="Archive",
                           base_url="https://data.invalid/", allowed_domains=["data.invalid"],
                           configuration=dict(max_pages=5, max_depth=2, delay_seconds=.1, max_duration_seconds=120,
                                              screenshots=False, respect_robots=True))
            db.add(site)
        schema = client.post("/api/extraction/schemas", headers=auth(keys[0]), json={"definition": {
            "name": "Stock", "record_selector": "tbody tr", "identity_fields": ["code"],
            "fields": {k: dict(type="string", method="css", selector="." + k, required=True)
                       for k in ("code", "name")}}})
        assert schema.status_code == 201
        cases = []
        for serial, spec in enumerate(CASES, 1):
            collection = client.post("/api/extraction/datasets", headers=auth(keys[0]), json={
                "name": f"Set {serial}", "website_id": site.id, "schema_id": schema.json()["id"]})
            assert collection.status_code == 201
            cases.append(exercise(client, keys, collection.json()["id"], serial, spec))
    engine.dispose()
    projection = json.dumps(cases, allow_nan=False)
    assert not any(key in projection for key in keys)
    print(projection)


def trial(sha, mode):
    from run import ENVIRONMENT, git

    work = "app"
    tree = git("rev-parse", sha + ":backend/app").decode().strip()
    archive = git("archive", f"{sha}:backend", work)
    with tempfile.TemporaryDirectory() as temp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as members:
            members.extractall(temp, filter="data")
        if mode == "matrix":
            command = [HERE / "measure.py", "--observe"]
        elif mode == "statement":
            command = [OTHER / "statements.py", "--observe"]
        else:
            (Path(temp) / "disposable-test").touch(exist_ok=False)
            command = [OTHER / "restart.py", "--supervisor", mode]
        proc = subprocess.run([sys.executable, "-IB", *command], cwd=temp, text=True, capture_output=True,
                              timeout=300, env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ})
        if proc.returncode:
            print([line.strip() for line in proc.stderr.splitlines() if line.strip().startswith('File "')][-6:])
            raise RuntimeError(f"Fixture failed at {sha[:7]} {mode}")
        return dict(sha=sha, app=tree, mode=mode, data=json.loads(proc.stdout))


def run():
    sys.path.insert(0, str(OTHER))
    cli = argparse.ArgumentParser()
    cli.add_argument("out", type=Path)
    cli.add_argument("--candidate")
    cli.add_argument("--loss", action="store_true")
    args = cli.parse_args()
    revisions = (BASE,)
    if args.candidate:
        from run import git
        other = git("rev-parse", "--verify", "--end-of-options", args.candidate + "^{commit}").decode().strip()
        revisions += (other,)
    rounds = 2 if args.candidate and not args.loss else 1
    modes = ("claim", "scratch", "receipt") if args.loss else ("statement", "matrix")
    with args.out.open("x") as f:
        for block in range(rounds):
            for pos, mode in enumerate(modes):
                reverse = pos % 2 if args.loss else block % 2
                for sha in revisions[::(-1 if reverse else 1)]:
                    record = trial(sha, mode)
                    print(json.dumps(dict(block=block, **record), separators=(",", ":"), allow_nan=False), file=f, flush=True)
                    print(sha[:7], block, mode, "observed", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--observe"]:
        observe()
    else:
        run()
