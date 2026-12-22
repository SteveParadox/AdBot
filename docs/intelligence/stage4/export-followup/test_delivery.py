"""Independent export-delivery exercises. Run from backend in an isolated pytest process."""
# ruff: noqa: E402
import asyncio
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import threading
import time
from types import ModuleType

import pytest
from fastapi import HTTPException
from sqlalchemy import event, insert, select

# Use only the suite's disposable SQLite schema and synthetic local app settings.
os.environ.update(ADBOT_TEST_DATABASE_URL="", ADBOT_TEST_REDIS_URL="")
sys.path.insert(0, str(Path.cwd() / "tests"))
from conftest import database as database
from app import extraction, jobs, worker
from app.agent import publication
from app.config import settings
from app.db import (
    AutomationControl, Dataset, DatasetExport, ExtractedRecord, ExtractionSchema, Job, Lease,
    RecordRevision, Website, engine, transaction,
)
from app.extraction import api, exporter

BASE = "2649b5c2aee6506b517ee066173e5b4e7f41775c"
INITIAL = "970bb4e16d773b82befc9cb15d011b321f139191"
REVISION = os.environ.get("EXPORT_FOLLOWUP_REVISION", INITIAL)
OWNER = "sample workspace"


def from_git(revision, name):
    """Load just this repository's exporter, with all other app files pinned."""
    assert len(revision) == 40 and all(char in "0123456789abcdef" for char in revision)
    path = "app/extraction/exporter.py"
    diff = subprocess.check_output(["git", "diff", "--name-only", "--relative", revision, "--", "app"], text=True)
    assert set(diff.splitlines()) <= {path}
    source = subprocess.check_output(["git", "show", f"{revision}:backend/{path}"])
    module = ModuleType(name)
    module.__package__ = "app.extraction"
    module.__file__ = f"{revision}/backend/{path}"
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


if REVISION != INITIAL:
    exporter = from_git(REVISION, "app.extraction.exporter")
    # Keep the worker's and API's local imports on the same implementation.
    sys.modules[exporter.__name__] = extraction.exporter = exporter
else:
    assert Path(exporter.__file__).read_bytes() == subprocess.check_output(
        ["git", "show", f"{INITIAL}:backend/app/extraction/exporter.py"])


def prepare(size=100, *, revisions=False, query=None, start=True, order="random", neighbors=0):
    """Queue one real export. Neighboring keys belong to a different dataset."""
    with transaction() as db:
        db.add(Website(id="site", owner=OWNER, name="Local", base_url="https://export.invalid",
                       allowed_domains=["export.invalid"], configuration={"max_duration_seconds": 90}))
        db.add(ExtractionSchema(id="schema", owner=OWNER, version=1, name="sample",
                                definition={"fields": {"name": {"type": "string"}}}))
        db.flush()
        for label in ["a", "b"]:
            db.add(Dataset(id=label, owner=OWNER, website_id="site", schema_id="schema",
                           name=label, options={"retention_days": 10}))
        db.flush()
        rows = [dict(id=f"{i:06}{label}", dataset_id=label, identity=str(i), content_hash=str(i),
                     data={"name": f"{label} 魚 {i:06}"}, original={}, provenance={}, validation_status="valid")
                for label, n in [("a", size), ("b", neighbors)] for i in range(n)]
        if order == "random":
            random.Random(411).shuffle(rows)
        if rows:
            db.execute(insert(ExtractedRecord), rows)
        if revisions and size:
            db.execute(insert(RecordRevision), [dict(record_id=row["id"], number=num,
                                                      data={"value": num}, provenance={})
                                                for row in rows if row["dataset_id"] == "a" for num in (2, 1)])
    key = api.start_export("a", api.ExportInput(include_revisions=revisions, query=query), OWNER)["job_id"]
    pair = jobs.claim()
    assert pair and pair[0] == key
    if start:
        begin(pair)
    return pair


def begin(pair):
    key, token = pair
    with transaction() as db:
        job = db.get(Job, key)
        assert jobs.acquire(db, f"execution:{key}", token, time.time(), deadline=job.lease_until)
        job.execution_state = {**job.execution_state, "worker_started": True}


def root():
    return settings().artifact_dir / "exports"


@pytest.fixture(autouse=True)
def output_dir(monkeypatch, tmp_path):
    assert engine.dialect.name == "sqlite"
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)


def verify(pair, ordered, revisions=False):
    with transaction() as db:
        job, item = db.get(Job, pair[0]), db.get(DatasetExport, pair[0])
        assert exporter.checked_snapshot(job, item)
        path = root() / item.filename
        payload = path.read_bytes()
        assert len(payload) == item.bytes and hashlib.sha256(payload).hexdigest() == item.options["content_sha256"]
        rows = json.loads(payload)["records"]
        assert len(rows) == item.rows == len(ordered)
        assert [row["id"] for row in rows] == [f"{i:06}a" for i in ordered]
        assert [row["data"] for row in rows] == [{"name": f"a 魚 {i:06}"} for i in ordered]
        if revisions:
            assert [[r["data"]["value"] for r in row["revisions"]] for row in rows] == [[1, 2]] * len(ordered)
        return path


def no_receipt(pair):
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, pair[0]).execution_state
    with pytest.raises(HTTPException) as denied:
        api.download(pair[0], OWNER)
    assert denied.value.status_code == 409


def after_close(monkeypatch, callback):
    """Inject a competing action only once, between file close and publication."""
    opening = Path.open
    closed = []

    @contextmanager
    def observed(path, file):
        with file:
            yield file
        if not closed:
            closed.append(path)
            callback(path)

    def opening_file(path, mode="r", *args, **kwargs):
        f = opening(path, mode, *args, **kwargs)
        return observed(path, f) if mode == "xb" and path.parent == root() else f

    monkeypatch.setattr(Path, "open", opening_file)
    return closed


@pytest.mark.parametrize("location", ["foreign", "same"])
def test_late_replacement_is_never_deleted_or_published(monkeypatch, location):
    pair = prepare()
    contents = b'{"records":[]}'
    targets = []

    def replace(path):
        destination = path if location == "same" else path.with_name("parallel.json")
        temporary = path.with_suffix(".part")
        temporary.write_bytes(contents)
        temporary.replace(destination)
        with transaction() as db:
            item = db.get(DatasetExport, pair[0])
            assert item.rows == 100 and not item.filename
            item.filename, item.bytes, item.rows = destination.name, len(contents), 0
        targets.append(destination)

    after_close(monkeypatch, replace)
    with pytest.raises(InterruptedError):
        exporter.export(*pair)
    no_receipt(pair)
    with transaction() as db:
        item = db.get(DatasetExport, pair[0])
        assert (item.filename, item.bytes, item.rows) == (targets[0].name, len(contents), 0)
    assert list(root().iterdir()) == targets and targets[0].read_bytes() == contents


def test_existing_name_is_never_truncated(monkeypatch):
    pair = prepare(101)
    opening = Path.open
    existing = []

    def reserve(path, mode="r", *args, **kwargs):
        if mode == "xb" and path.parent == root():
            assert not existing and not path.exists()
            with opening(path, "xb") as first:
                first.write(b"first writer")
            existing.append(path)
        return opening(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", reserve)
    with pytest.raises(FileExistsError):
        exporter.export(*pair)
    assert len(existing) == 1 and list(root().iterdir()) == existing
    assert existing[0].read_bytes() == b"first writer"
    no_receipt(pair)


@pytest.mark.parametrize("action", ["operator", "website", "slot", "dataset", "selection", "stop", "resume"])
def test_pause_between_close_and_commit_rechecks_everything(monkeypatch, action):
    pair = prepare(201, query={"sort": [{"field": "name", "direction": "desc"}], "limit": 200})
    stop = threading.Event()
    waits = []

    def pause(path):
        with transaction() as db:
            db.get(Job, pair[0]).pause_requested = True
            assert db.get(DatasetExport, pair[0]).rows == 200
            assert path.is_file()

    def wait(timeout):
        assert timeout > 0 and not waits
        waits.append(True)
        no_receipt(pair)
        with transaction() as db:
            db.get(Job, pair[0]).pause_requested = False
            if action == "operator":
                db.merge(AutomationControl(id=1, policy={"disabled": ["export"]}))
            if action == "website":
                db.merge(AutomationControl(id=1, policy={"disabled_websites": ["site"]}))
            if action == "slot":
                db.get(Lease, "execution:" + pair[0]).expires_at = 0
            if action == "dataset":
                db.get(Dataset, "a").version += 1
            if action == "selection":
                item = db.get(DatasetExport, pair[0])
                item.options = {**item.options, "columns": ["name"]}
            if action == "stop":
                stop.set()

    staged = after_close(monkeypatch, pause)
    monkeypatch.setattr(stop, "wait", wait)
    if action == "resume":
        exporter.export(*pair, stop)
        assert verify(pair, range(200, 0, -1)) == staged[0]
    else:
        with pytest.raises((InterruptedError, ValueError)):
            exporter.export(*pair, stop)
        no_receipt(pair)
        assert not list(root().iterdir())
    assert waits == [True] and len(staged) == 1


@pytest.mark.parametrize("action", ["claim", "replace", "remove"])
def test_same_name_collision_preserves_outcome(monkeypatch, action):
    pair = prepare(0)
    expected = []

    def collide(path):
        if action == "claim":
            with transaction() as db:
                item = db.get(DatasetExport, pair[0])
                item.filename, item.rows, item.bytes = path.name, 0, path.stat().st_size
        if action == "replace":
            temporary = path.with_suffix(".part")
            temporary.write_bytes(b"x" * path.stat().st_size)
            temporary.replace(path)
        if action == "remove":
            path.unlink()
        expected.append(path.read_bytes() if path.exists() else None)

    staged = after_close(monkeypatch, collide)
    with pytest.raises((InterruptedError, ValueError, OSError)):
        exporter.export(*pair)
    no_receipt(pair)
    assert (staged[0].read_bytes() if staged[0].exists() else None) == expected[0]


def expire(pair):
    with transaction() as db:
        job = db.get(Job, pair[0])
        assert job.lease_token == pair[1]
        job.lease_until = 0
        for row in db.scalars(select(Lease).where(Lease.token == pair[1])):
            row.expires_at = 0
    jobs.recover_expired()
    current = jobs.claim()
    assert current and current[0] == pair[0] and current[1] != pair[1]
    return current


def assert_final(pair, status):
    with transaction() as db:
        job = db.get(Job, pair[0])
        assert job.status == status and not job.lease_until
        assert not db.scalar(select(Lease).where(Lease.expires_at > time.time()))


def test_new_lease_can_complete_before_previous_writer_attempts_publication(monkeypatch):
    stale = prepare(101, neighbors=211)
    current = []

    def reissue(path):
        pair = expire(stale)
        current.append(pair)
        asyncio.run(worker.execute(*pair))
        assert_final(pair, "completed")
        assert verify(pair, range(101)) != path

    staged = after_close(monkeypatch, reissue)
    with pytest.raises(InterruptedError):
        exporter.export(*stale)
    assert len(current) == len(staged) == 1 and not staged[0].exists()
    final = verify(current[0], range(101))
    assert list(root().iterdir()) == [final]
    response = api.download(stale[0], OWNER)
    try:
        response.snapshot.seek(0)
        assert response.snapshot.read() == final.read_bytes()
    finally:
        response.snapshot.close()
    with pytest.raises(HTTPException) as other:
        api.download(stale[0], "different workspace")
    assert other.value.status_code == 404


@pytest.mark.parametrize("mutate", [False, True])
async def test_committed_receipt_reissue_is_read_only(mutate):
    pair = prepare(199, neighbors=411)
    exporter.export(*pair)
    path = verify(pair, range(199))
    stamp = path.stat().st_mtime_ns
    payload = path.read_bytes()
    if mutate:
        with transaction() as db:
            db.get(Dataset, "a").version += 1
    current = expire(pair)
    await worker.execute(*current)
    assert_final(current, "failed" if mutate else "completed")
    assert list(root().iterdir()) == [path] and path.stat().st_mtime_ns == stamp and path.read_bytes() == payload
    if mutate:
        with pytest.raises(HTTPException) as refusal:
            api.download(pair[0], OWNER)
        assert refusal.value.status_code == 409
    else:
        assert verify(current, range(199)) == path


async def test_worker_cancellation_during_flush_does_not_publish(monkeypatch):
    pair = prepare(100, start=False)
    loop = asyncio.get_running_loop()
    reached = asyncio.Event()
    stops, seen = [], []
    flush, export = publication.commit_fence, exporter.export

    def capture(key, token, stop):
        stops.append(stop)
        return export(key, token, stop)

    def hold(db, *args, **kwargs):
        flush(db, *args, **kwargs)
        item = db.get(DatasetExport, pair[0])
        if item and item.filename:
            loop.call_soon_threadsafe(reached.set)
            seen.append(stops[0].wait(5))

    monkeypatch.setattr(exporter, "export", capture)
    monkeypatch.setattr(publication, "commit_fence", hold)
    task = asyncio.create_task(worker.execute(*pair))
    try:
        await asyncio.wait_for(reached.wait(), 8)
    finally:
        task.cancel()
        await asyncio.wait_for(task, 8)
    assert len(stops) == 1 and seen == [True]
    no_receipt(pair)
    assert_final(pair, "cancelled")
    assert not list(root().iterdir())


@contextmanager
def trace_sql():
    """Count SQLite instructions, including iteration, on the direct single-thread writer."""
    statements, steps = Counter(), Counter()
    current = ""

    def tick():
        steps[current] += 1
        return 0

    def begin_sql(conn, cursor, statement, _params, _context, _many):
        nonlocal current
        statement = statement.lower()
        if "extracted_records" in statement:
            current = "probe" if "exists (" in statement or "max(" in statement else "records"
        else:
            current = "other"
        statements[current] += 1
        conn.connection.driver_connection.set_progress_handler(tick, 1)

    def end_sql(raw, _):
        if raw is not None:
            raw.set_progress_handler(None, 0)

    event.listen(engine, "before_cursor_execute", begin_sql)
    event.listen(engine, "checkin", end_sql)
    try:
        yield statements, steps
    finally:
        event.remove(engine, "before_cursor_execute", begin_sql)
        event.remove(engine, "checkin", end_sql)


@pytest.mark.parametrize(("size", "revisions", "order"), [
    (0, False, "random"), (100, False, "ascending"), (300, False, "ascending"),
    (1000, False, "ascending"), (1000, False, "random"),
    (100, True, "ascending"), (100, True, "random"),
])
def test_sql_and_order(size, revisions, order):
    versions = (("before", from_git(BASE, "app.extraction.before")), ("candidate", exporter))
    spec = api.ExportInput(include_revisions=revisions)
    pair = prepare(size, revisions=revisions, order=order, neighbors=size + 53)
    records = {}
    first = None
    for label, source in versions:
        if label == "candidate":
            key = api.start_export("a", spec, OWNER)["job_id"]
            pair = jobs.claim()
            assert pair[0] == key
            begin(pair)
        with trace_sql() as (calls, instructions):
            source.export(*pair)
        payload = verify(pair, range(size), revisions).read_bytes()
        if first is None:
            first = payload
        assert payload == first
        with transaction() as db:
            job = db.get(Job, pair[0])
            job.status, job.lease_until = "completed", 0
            jobs.release_lease(db, *pair)
        records[label] = dict(calls=calls, instructions=instructions,
                              total_calls=sum(calls.values()), total_steps=sum(instructions.values()))
    print("SQL_WORK", json.dumps(dict(sqlite=sqlite3.sqlite_version, order=order, size=size,
                                      revisions=revisions, neighbors=size+53, **records), sort_keys=True))
    assert records["candidate"]["total_calls"] <= records["before"]["total_calls"]
    assert records["candidate"]["calls"]["records"] == max(1, size if revisions else (size + 99) // 100)
    assert len(list(root().iterdir())) == 2


async def test_replace_while_receipt_flushes_blocks_worker_delivery(monkeypatch):
    pair = prepare(100, start=False)
    flush = publication.commit_fence
    replacements = {}

    def flush_and_replace(db, *args, **kwargs):
        flush(db, *args, **kwargs)
        artifact = db.get(DatasetExport, pair[0])
        job = db.get(Job, pair[0])
        if artifact.filename and job.status == "running":
            assert "export_receipt" in job.execution_state and not replacements
            target = root() / artifact.filename
            replacement = target.with_suffix(".part")
            replacement.write_bytes(b"x" * artifact.bytes)
            replacement.replace(target)
            replacements[target] = target.read_bytes()

    monkeypatch.setattr(publication, "commit_fence", flush_and_replace)
    await worker.execute(*pair)
    assert_final(pair, "failed")
    assert len(replacements) == 1
    assert {p: p.read_bytes() for p in root().iterdir()} == replacements
    with pytest.raises(HTTPException) as blocked:
        api.download(pair[0], OWNER)
    assert blocked.value.status_code == 409
    no_receipt(pair)
    with transaction() as db:
        assert db.get(DatasetExport, pair[0]).filename is None


async def test_prior_name_cannot_lose_new_delivery_on_expiration(monkeypatch):
    """A missing earlier file leaves a live database claim until its deadline."""
    from types import SimpleNamespace

    first = prepare(1, start=False)
    repeated = "00000000-0000-4000-8000-000000000001"
    with monkeypatch.context() as early:
        early.setattr(exporter, "uid", lambda: repeated)
        early.setattr(settings(), "extraction_export_ttl_seconds", 30)
        await worker.execute(*first)
    assert_final(first, "completed")
    old_path = verify(first, range(1))
    with transaction() as db:
        first_expiry = db.get(DatasetExport, first[0]).expires_at
    old_path.unlink()
    second_id = api.start_export("a", api.ExportInput(query={"limit": 1}), OWNER)["job_id"]
    second = jobs.claim()
    assert second and second[0] == second_id
    with monkeypatch.context() as delivery:
        names = iter([repeated, "00000000-0000-4000-8000-000000000002"])
        delivery.setattr(exporter, "uid", lambda: next(names))
        delivery.setattr(settings(), "extraction_export_ttl_seconds", 600)
        await worker.execute(*second)
    with transaction() as db:
        result = db.get(Job, second_id).status
        assert result in {"completed", "failed"}
        assert db.get(DatasetExport, first[0]).filename == old_path.name
    assert_final(second, result)
    if result == "failed":
        no_receipt(second)
        assert not old_path.exists()
        return
    new_path = verify(second, range(1))
    with monkeypatch.context() as cleanup:
        cleanup.setattr(exporter, "time", SimpleNamespace(time=lambda: first_expiry + 1))
        with transaction() as db:
            assert db.get(DatasetExport, second_id).expires_at > first_expiry + 1
            exporter.cleanup(db)
    assert new_path.is_file(), "prior expiry removed the newer committed delivery"
    assert verify(second, range(1)) == new_path and new_path != old_path


async def test_expired_legacy_alias_cannot_remove_live_bytes():
    """Pre-existing duplicate names still need safe expiry after the generator changes."""
    first = prepare(1, start=False)
    await worker.execute(*first)
    assert_final(first, "completed")
    old_path = verify(first, range(1))
    second_id = api.start_export("a", api.ExportInput(query={"limit": 1}), OWNER)["job_id"]
    second = jobs.claim()
    assert second and second[0] == second_id
    await worker.execute(*second)
    assert_final(second, "completed")
    new_path = verify(second, range(1))
    assert new_path != old_path
    old_path.unlink()
    with transaction() as db:
        old = db.get(DatasetExport, first[0])
        old.filename, old.expires_at = new_path.name, time.time() - 1
    with transaction() as db:
        exporter.cleanup(db)
    with transaction() as db:
        assert db.get(DatasetExport, first[0]).filename is None
    assert new_path.is_file() and verify(second, range(1)) == new_path


@pytest.mark.parametrize("revisions", [False, True])
def test_lookahead_rechecked_after_progress(monkeypatch, revisions):
    size = 2 if revisions else 101
    pair = prepare(size, revisions=revisions, neighbors=2 * size)
    with transaction() as db:
        job = db.get(Job, pair[0])
        item = db.get(DatasetExport, pair[0])
        scope = {f"{i:06}a": str(i) for i in range(size)}
        item.options = {**item.options, "source_record_hashes": scope}
        exporter.bind_intent(job, item)
    seen = []

    @contextmanager
    def interrupt():
        with transaction() as db:
            yield db
        if not seen:
            with transaction() as db:
                item = db.get(DatasetExport, pair[0])
                if item.bytes and item.rows and not item.filename:
                    seen.append(item.rows)
                    # Isolate rereading the lookahead from the dataset version check.
                    tail = db.get(ExtractedRecord, f"{size - 1:06}a")
                    tail.content_hash = "changed-after-progress"

    monkeypatch.setattr(exporter, "transaction", interrupt)
    with pytest.raises(ValueError, match="Task records changed"):
        exporter.export(*pair)
    assert seen == [size - 1]
    no_receipt(pair)
    assert not list(root().iterdir())
