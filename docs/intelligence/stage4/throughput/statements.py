"""Account for one direct export, retaining only operation counts and application code locations."""
import asyncio
from collections import Counter
from hashlib import blake2s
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
import threading
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent


def trace(engine):
    from sqlalchemy import event

    prefix = str(Path.cwd() / "app") + os.sep
    salt = secrets.token_bytes(32)
    by_site, repeated, lock = Counter(), Counter(), threading.Lock()
    totals = Counter()

    @event.listens_for(engine, "begin")
    def reset(connection):
        connection.info["study"] = {}

    @event.listens_for(engine, "before_cursor_execute")
    def count(connection, cursor, statement, args, context, many):
        op = statement.split(None, 1)[0].upper()
        frame = sys._getframe(1)
        callers = []
        while frame:
            code = frame.f_code
            if code.co_filename.startswith(prefix):
                name = code.co_filename[len(prefix):].removesuffix(".py").replace(os.sep, ".")
                callers.append(name + "." + code.co_qualname.replace(".<locals>", ""))
            frame = frame.f_back
        source = callers[0] if callers else "outside_app"
        stage = next((name for name in callers if name.startswith(
            ("worker.", "jobs.claim", "extraction.exporter.export"))), "other")
        label = f"{stage} / {source}"
        with lock:
            totals[op if op in {"INSERT", "SELECT", "UPDATE", "SAVEPOINT", "RELEASE", "ROLLBACK"} else "other"] += 1
            by_site[label] += 1
            seen = connection.info.setdefault("study", {})
            if op != "SELECT":
                seen.clear()
            elif connection.in_transaction():
                fingerprint = blake2s(repr((statement, args)).encode(), key=salt).digest()
                if fingerprint in seen:
                    repeated[seen[fingerprint] + " -> " + label] += 1
                seen[fingerprint] = label

    def remove():
        event.remove(engine, "before_cursor_execute", count)
        event.remove(engine, "begin", reset)

    return totals, by_site, repeated, remove


def observe():
    if {p.name for p in Path.cwd().iterdir()} != {"app"}:
        raise RuntimeError("Use a disposable application archive")
    sys.path[:0] = [str(Path.cwd()), str(HERE)]
    logging.disable(logging.CRITICAL)
    keys = [secrets.token_urlsafe(32) for _ in range(2)]
    os.environ.update(
        ADBOT_API_KEYS=",".join(keys), ADBOT_DATABASE_URL="sqlite:///jobs.db", ADBOT_REDIS_URL="",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_MEMORY_ENABLED="false", ADBOT_AGENT_MEMORY_ENABLED="false", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "out"), ADBOT_MAX_CONCURRENCY="1", ADBOT_MAX_BROWSER_SESSIONS="1",
        ADBOT_MAX_IO_THREADS="4")
    from fastapi.testclient import TestClient
    from app import jobs, worker
    from app.db import Base, engine
    from app.main import app
    from fixtures import seed
    from probe import inspect

    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        collection = seed(client, keys, "abandoned", 0)
        start = time.time()
        totals, sites, repeated, remove = trace(engine)
        try:
            pair = jobs.claim()
            assert pair[0] == collection["file00"]["key"]
            asyncio.run(worker.execute(*pair))
        finally:
            remove()
        output = inspect(client, keys, SimpleNamespace(reads=[], other=0, blocked=0), collection, start, {})
    engine.dispose()
    projection = json.dumps(dict(totals=totals, sites=sites, repeated=repeated, **output), allow_nan=False)
    assert not any(key in projection for key in keys)
    print(projection)


def checks(row):
    from grade import accepted

    job = row["jobs"]["file00"]
    return dict(
        outcome=accepted(job) and job["kind"] == "csv" and not job["retries"],
        terminal=[ev for _, ev, _ in row["events"]] == ["started", "completed"],
        stored=row["files"] == 1 and not row["unreferenced"] and not row["missing"],
        released=not (row["live_leases"] or row["assignments"] or job["active_lease"]),
        totals=sum(row["totals"].values()) == sum(row["sites"].values()) > 0
        and sum(row["repeated"].values()) <= row["totals"]["SELECT"])


def run(path):
    from run import BASE, CANDIDATE, ENVIRONMENT, git
    from validate import RECOVERY, JOINT

    with path.open("x") as output:
        for revision in (BASE, CANDIDATE, RECOVERY, JOINT):
            with tempfile.TemporaryDirectory() as root:
                archive = git("archive", revision + ":backend", "app")
                with tarfile.open(fileobj=io.BytesIO(archive)) as members:
                    members.extractall(root, filter="data")
                process = subprocess.run(
                    [sys.executable, "-IB", Path(__file__).resolve(), "--observe"],
                    cwd=root, env={k: os.environ[k] for k in ENVIRONMENT if k in os.environ},
                    text=True, capture_output=True, timeout=120, check=True)
            row = json.loads(process.stdout)
            verdict = checks(row)
            print(json.dumps(dict(sha=revision, checks=verdict, **row), separators=(",", ":")), file=output, flush=True)
            print(revision[:7], sum(row["totals"].values()), sum(row["repeated"].values()), verdict, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--observe"]:
        observe()
    else:
        run(Path(sys.argv[1]))
