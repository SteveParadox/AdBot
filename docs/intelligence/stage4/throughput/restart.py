"""Lose only a private test worker at a durable commit and start another on the same SQLite queue."""
import argparse
import asyncio
from hashlib import sha256
import io
import json
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
LOST = 75
MODES = ("claim", "receipt", "scratch")


def interrupted_child(mode):
    if (os.environ.get("ADBOT_DATABASE_URL") != "sqlite:///jobs.db" or
            not Path("disposable-test").is_file() or mode not in MODES):
        raise RuntimeError("Missing private test setup")
    sys.path.insert(0, str(Path.cwd()))
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app import worker
    from app.db import AutomationEvent, DatasetExport

    @event.listens_for(Session, "after_flush")
    def arm(session, _context):
        if mode == "claim":
            selected = any(isinstance(e, AutomationEvent) and e.event_type == "started" for e in session.new)
        elif mode == "scratch":
            selected = any(isinstance(e, DatasetExport) and e.rows and e.bytes and not e.filename for e in session.dirty)
        else:
            selected = any(isinstance(e, DatasetExport) and e.filename for e in session.dirty)
        if selected:
            session.info["test_loss"] = True

    @event.listens_for(Session, "after_commit")
    def stop(session):
        if session.info.get("test_loss") and not session.in_nested_transaction():
            # The crash is deliberate. Do not run normal cancellation and lease cleanup.
            os._exit(LOST)

    asyncio.run(worker.main())


def snapshot(session, key):
    from app.db import DatasetExport

    artifact = session.get(DatasetExport, key)
    if not artifact.filename:
        return None
    path = Path("out/exports") / artifact.filename
    stat = path.stat()
    return artifact.filename, stat.st_ino, stat.st_mtime_ns, sha256(path.read_bytes()).digest()


def supervisor(mode):
    if (mode not in MODES or not Path("disposable-test").is_file()
            or {p.name for p in Path.cwd().iterdir()} != {"app", "disposable-test"}):
        raise RuntimeError("Restart controls require a fresh private application archive")
    sys.path[:0] = [str(Path.cwd()), str(HERE)]
    logging.disable(logging.CRITICAL)
    keys = [secrets.token_urlsafe(32) for _ in range(2)]
    if mode == "scratch":
        from scratch import LIFETIME, Writing, seed_json
        os.environ["ADBOT_EXTRACTION_EXPORT_TTL_SECONDS"] = str(LIFETIME)
    os.environ.update(
        ADBOT_API_KEYS=",".join(keys), ADBOT_DATABASE_URL="sqlite:///jobs.db", ADBOT_REDIS_URL="",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_MEMORY_ENABLED="false", ADBOT_AGENT_MEMORY_ENABLED="false", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "out"), ADBOT_MAX_CONCURRENCY="1", ADBOT_MAX_BROWSER_SESSIONS="1",
        ADBOT_LEASE_SECONDS="30", ADBOT_MAX_IO_THREADS="4")
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from app.db import Base, engine, Job, Session, Website
    from app.main import app
    from fixtures import auth, seed
    from probe import load, inspect

    seconds = 5 if mode == "claim" else 120

    @event.listens_for(Website, "before_insert")
    def duration(_mapper, _connection, site):
        site.configuration = {**site.configuration, "max_duration_seconds": seconds}

    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        jobs = seed_json(client, keys) if mode == "scratch" else seed(client, keys, "persisted", 0)
        key = jobs["file00"]["key"]
        with Session() as db:
            assert db.get(Job, key).snapshot["configuration"]["max_duration_seconds"] == seconds
        child = subprocess.run([sys.executable, "-IB", Path(__file__).resolve(), "--loss", mode],
                               capture_output=True, timeout=65)
        if child.returncode != LOST:
            raise RuntimeError("Did not observe the selected commit")
        with Session() as db:
            job = db.get(Job, key)
            expiry = job.lease_until
            before = snapshot(db, key)
            live = job.status == "running" and time.time() < expiry
            started = bool(job.execution_state.get("worker_started"))
            writing = Writing(db, job) if mode == "scratch" else None
        preview = client.get(f"/api/extraction/exports/{key}/download", headers=auth(keys[0]))
        if writing:
            writing.before(client, keys)
        since = time.time()
        restart, costs = load(1, 1)
        result = inspect(client, keys, SimpleNamespace(reads=[], other=0, blocked=0), jobs, restart, {})
        with Session() as db:
            after = snapshot(db, key)
        if writing:
            result["scratch"] = writing.cleanup(client, keys, after)
    engine.dispose()
    encoded = json.dumps(dict(
        profile=mode, seconds=seconds, live=live, marked_started=started, before_http=preview.status_code,
        existed=bool(before), same_file=bool(before and before == after), remaining_s=expiry - since,
        expires_at_s=expiry - restart, costs=costs, **result), allow_nan=False)
    assert not any(k in encoded for k in keys)
    print(encoded)


def checks(row):
    from grade import accepted

    if row["profile"] == "scratch":
        from scratch import checks as scratch_checks
        return scratch_checks(row)

    job = row["jobs"]["file00"]
    recovered = [t for _, ev, t in row["events"] if ev == "recovered"]
    positive = row["profile"] == "receipt"
    expected = "completed" if positive else "failed"
    return dict(
        staged=row["live"] and row["existed"] == positive and row["marked_started"] == positive,
        ownership=row["before_http"] == 409 and job["other_http"] == 404,
        recovery=len(recovered) == job["retries"] == 1 and recovered[0] >= row["expires_at_s"],
        terminal=[ev for _, ev, t in row["events"] if ev in ("failed", "completed", "cancelled")] == [expected],
        files=row["files"] == int(positive) and row["same_file"] == positive and not row["unreferenced"],
        output=accepted(job) if positive else job["state"] == "failed" and job["http"] == 409 and not job["saved"],
        released=not (row["live_leases"] or row["assignments"] or job["active_lease"]))


def run(output, scratch):
    from run import CANDIDATE, ENVIRONMENT, git

    revisions = (CANDIDATE, "3162cc1d17b794c1d19009965f5082fb39a24f67")
    cases = (("claim", revisions), ("receipt", revisions[::-1]))
    if scratch:
        from scratch import REVISION
        cases = (("scratch", (REVISION,)),)
    with output.open("x") as f:
        for mode, pair in cases:
            for sha in pair:
                archive = git("archive", f"{sha}:backend", "app")
                with tempfile.TemporaryDirectory() as root:
                    with tarfile.open(fileobj=io.BytesIO(archive)) as members:
                        members.extractall(root, filter="data")
                    (Path(root) / "disposable-test").touch(exist_ok=False)
                    proc = subprocess.run(
                        [sys.executable, "-IB", Path(__file__).resolve(), "--supervisor", mode],
                        text=True, capture_output=True, cwd=root, env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ})
                if proc.returncode:
                    for line in proc.stderr.splitlines():
                        if line.strip().startswith('File "'):
                            print(line.strip())
                    raise RuntimeError("Restart fixture unavailable")
                row = dict(sha=sha, **json.loads(proc.stdout))
                result = checks(row)
                print(json.dumps(dict(**row, checks=result), separators=(",", ":")), file=f, flush=True)
                print(sha[:7], mode, round(row["costs"]["drain_s"], 2), sum(result.values()), len(result), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--loss"]:
        interrupted_child(sys.argv[2])
    elif sys.argv[1:2] == ["--supervisor"]:
        supervisor(sys.argv[2])
    else:
        cli = argparse.ArgumentParser()
        cli.add_argument("output", type=Path)
        cli.add_argument("--scratch", action="store_true", help="only run the intermediate observation")
        args = cli.parse_args()
        run(args.output, args.scratch)
