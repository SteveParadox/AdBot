"""One fresh queue and independent child workers. Run through run.py with an exact Git revision."""
import csv
import io
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fixtures import AGING, FAULTS, FIELDS, Handler, auth, interrupt, inventory, pages, seed  # noqa: E402


def memory(pids):
    """Sample descendants of these workers only. Shared pages can be counted more than once."""
    pending = list(pids)
    seen = set()
    total = misses = 0
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        root = Path(f"/proc/{pid}")
        try:
            total += int((root / "statm").read_text().split()[1]) * (os.sysconf("SC_PAGE_SIZE") // 1024)
            for task in (root / "task").iterdir():
                try:
                    pending.extend(int(s) for s in (task / "children").read_text().split())
                except FileNotFoundError:
                    continue
        except (FileNotFoundError, ProcessLookupError):
            misses += 1
    return total, misses


def load(workers, count):
    procs, samples = [], []
    cold = time.monotonic()
    try:
        for index in range(workers):
            procs.append(subprocess.Popen([sys.executable, "-IB", HERE / "meter.py", str(index)],
                                          stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL))
        while not all(Path(f"ready-{i}").exists() for i in range(workers)):
            if time.monotonic() - cold >= 60 or any(p.poll() is not None for p in procs):
                raise TimeoutError("Worker entry")
            time.sleep(.01)
        with sqlite3.connect("file:jobs.db?mode=ro", uri=True, timeout=5) as connection:
            pids = [p.pid for p in procs]
            start = time.time()
            clock = time.monotonic()
            Path("release").touch()
            while True:
                terminal, = connection.execute(
                    "SELECT count(*) FROM automation_jobs WHERE status IN ('completed','cancelled','failed')"
                ).fetchone()
                if terminal == count:
                    break
                if any(p.poll() is not None for p in procs) or time.monotonic() - clock > 200:
                    raise TimeoutError("Drain")
                if not samples or time.monotonic() - samples[-1][0] >= .10:
                    samples.append((time.monotonic(), *memory(pids)))
                time.sleep(.015)
            elapsed = time.monotonic() - clock
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=25)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
    if any(p.returncode for p in procs):
        raise RuntimeError("Worker interrupted")
    return start, dict(drain_s=elapsed, cold_s=clock - cold, teardown_s=time.monotonic() - clock - elapsed,
                       sampled_tree_rss_kib=max((x[1] for x in samples), default=None), samples=len(samples),
                       missed_pids=sum(x[2] for x in samples),
                       meters=[json.loads(Path(f"meter-{i}.json").read_text()) for i in range(workers)])


def inspect_job(client, keys, server, job, session):
    from sqlalchemy import select
    from app.db import AgentTask, AgentStep, DatasetExport, ExtractionRun, PageVisit

    key, owner, kind = job["key"], job["owner"], job["kind"]
    values = {}
    if kind in ("csv", "json"):
        target = f"/api/extraction/exports/{key}/download"
        expected = inventory(job["group"], 100)
    elif kind == "extraction":
        target = f"/api/extraction/datasets/{job['dataset']}/records"
        expected = inventory(6, 9)
    else:
        target = f"/api/agent/tasks/{key}"
        expected = inventory(4 + owner, 12)
    read = client.get(target, headers=auth(keys[owner]))
    values["other_http"] = client.get(target, headers=auth(keys[1 - owner])).status_code
    values["http"] = read.status_code
    rows = []
    if kind in ("csv", "json"):
        saved = session.get(DatasetExport, key)
        values["saved"] = bool(saved.filename)
        values["bytes"] = saved.bytes
        values["artifact"] = False
        if read.status_code == 200:
            if kind == "json":
                rows = [r["data"] for r in read.json()["records"]]
            else:
                rows = list(csv.DictReader(io.StringIO(read.text)))
            values["artifact"] = saved.rows == len(rows) and saved.bytes == len(read.content)
    elif kind == "extraction":
        run = session.get(ExtractionRun, key)
        visits = session.scalars(select(PageVisit).where(PageVisit.job_id == key)).all()
        values.update(visited=len(visits), extracted=run.valid_count, extraction_status=run.status,
                      source=len(visits) == 1 and visits[0].http_status == 200
                      and visits[0].final_url == f"http://127.0.0.1:{server.server_port}/batch")
        if read.status_code == 200:
            rows = [r["data"] for r in read.json()["items"]]
    else:
        task = session.get(AgentTask, key)
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == key).order_by(AgentStep.number)).all()
        values.update(calls=task.model_calls, input_tokens=task.prompt_tokens, output_tokens=task.completion_tokens,
                      steps=[s.decision.get("decision") for s in steps], citations=0)
        result = read.json().get("result", {}) if read.status_code == 200 else {}
        values.update(complete=result.get("verification", {}).get("complete"), pending=bool(task.pending_step_id),
                      agrees=task.result == result)
        directory = result.get("directory", {})
        records = directory.get("records", [])
        claims, evidence = result.get("claims", []), result.get("evidence", [])
        values.update(claims=len(claims), evidence=len(evidence), unknown=directory.get("unknown"))
        observed = {s.id: s.observation.get("url") for s in steps}
        seen = set()
        for i, r in enumerate(records):
            cells = r.get("cells", [])
            rows.append(dict(zip(FIELDS, cells)) if len(cells) == len(FIELDS) else {})
            source = f"http://127.0.0.1:{server.server_port}/stock/{owner}" + ("?page=2" if i >= 6 else "")
            quote = " | ".join(cells)
            ref = r["id"]
            if (ref and ref not in seen and i < len(claims) and i < len(evidence)
                    and r["observed_url"] == observed.get(r["step_id"]) == source
                    and claims[i] == {"text": quote, "evidence_ids": [ref]}
                    and [evidence[i].get(k) for k in ("id", "quote", "step_id", "url", "source_url")]
                    == [ref, quote, r["step_id"], source, source]):
                values["citations"] += 1
            seen.add(ref)
    unique = {json.dumps(r, sort_keys=True) for r in rows}
    expected_rows = {json.dumps(r, sort_keys=True) for r in expected}
    values.update(rows=len(rows), expected=len(expected), correct=len(unique & expected_rows),
                  duplicates=len(rows) - len(unique))
    return values


def inspect(client, keys, server, jobs, start, fault):
    from sqlalchemy import select
    from app.db import AutomationEvent, DatasetExport, Job, Lease, NetworkAssignment, Session

    labels = {j["key"]: name for name, j in jobs.items()}
    results, events = {}, []
    with Session() as session:
        for row in session.scalars(select(AutomationEvent).order_by(AutomationEvent.id)):
            if row.event_type in ("recovered", "started", "failed", "cancelled", "completed"):
                events.append([labels[row.job_id], row.event_type, round(row.timestamp - start, 6)])
        for name, j in jobs.items():
            job = session.get(Job, j["key"])
            results[name] = dict(
                owner=j["owner"], group=j["group"], kind=j["kind"], state=job.status, retries=job.retry_count,
                active_lease=job.lease_until > time.time(), **inspect_job(client, keys, server, j, session))
        published = {x.filename for x in session.scalars(select(DatasetExport)) if x.filename}
        files = {p.name for p in Path("out/exports").glob("*")}
        if fault:
            original = fault.pop("original")
            fault.update(existing_before=bool(original), reused=bool(original and original in published))
        return dict(
            events=events, jobs=results, files=len(files), unreferenced=len(files - published),
            missing=len(published - files), fault=fault, reads=server.reads, writes=server.blocked, other=server.other,
            live_leases=sum(x.expires_at > time.time() for x in session.scalars(select(Lease))),
            assignments=sum(x.active for x in session.scalars(select(NetworkAssignment))))


def run(profile, slots, workers, server):
    sys.path.insert(0, str(Path.cwd()))
    keys = [secrets.token_urlsafe(32) for _ in range(2)]
    os.environ.update(
        ADBOT_API_KEYS=",".join(keys), ADBOT_DATABASE_URL="sqlite:///jobs.db", ADBOT_REDIS_URL="",
        ADBOT_FIXTURE_MODE="true", ADBOT_FIXTURE_PORT=str(server.server_port), ADBOT_ENVIRONMENT="development",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_MEMORY_ENABLED="false", ADBOT_AGENT_MEMORY_ENABLED="false", ADBOT_BROWSER_SESSION_PERSISTENCE="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "out"), ADBOT_MAX_CONCURRENCY=str(slots), ADBOT_MAX_BROWSER_SESSIONS=str(slots),
        ADBOT_PRIORITY_AGING_SECONDS=str(AGING), ADBOT_MAX_IO_THREADS="4")
    from fastapi.testclient import TestClient
    from app.db import Base, engine
    from app.main import app

    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        jobs = seed(client, keys, profile, server.server_port)
        fault = interrupt(profile, jobs) if profile in FAULTS else {}
        start, costs = load(workers, len(jobs))
        outcome = inspect(client, keys, server, jobs, start, fault)
    engine.dispose()
    encoded = json.dumps(dict(costs=costs, **outcome), allow_nan=False, separators=(",", ":"))
    assert not any(k in encoded for k in keys)
    print(encoded, flush=True)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as fixture:
        fixture.reads, fixture.pages = [], pages()
        fixture.other = fixture.blocked = 0
        thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            run(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), fixture)
        finally:
            fixture.shutdown()
            thread.join()
