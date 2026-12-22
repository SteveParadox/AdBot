"""Real export pages and interruptions on the existing writer and database."""
from contextlib import contextmanager
import json
from pathlib import Path
import threading
import time

import pytest
from sqlalchemy import event, insert

from app import jobs, worker
from app.agent import publication
from app.config import settings
from app.db import (
    AutomationControl, Dataset, DatasetExport, ExtractedRecord, Job, Lease, NetworkAssignment, Website, transaction,
)
from app.extraction import exporter
from test_extraction import setup_dataset
from test_worker_admission import begin


@pytest.fixture
def records(client, target, monkeypatch, tmp_path):
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)
    _, group = setup_dataset(client, target)

    def prepare(size=100, **options):
        rows = [dict(id=f"k{n:04}", dataset_id=group["id"], data={"name": f"Label {n:04}"},
                     original={}, provenance={}, identity=str(n), content_hash=str(n),
                     validation_status="valid") for n in range(size)]
        if rows:
            with transaction() as db:
                db.execute(insert(ExtractedRecord), list(reversed(rows)))
        res = client.post(f"/api/extraction/datasets/{group['id']}/exports", json={"format": "json", **options})
        assert res.status_code == 201
        pair = jobs.claim()
        assert pair[0] == res.json()["job_id"]
        begin(*pair)
        return pair

    return prepare


def check_file(key):
    with transaction() as db:
        job = db.get(Job, key)
        artifact = db.get(DatasetExport, key)
        assert exporter.checked_snapshot(job, artifact)
        path = settings().artifact_dir / "exports" / artifact.filename
        assert path.stat().st_size == artifact.bytes
        result = json.loads(path.read_text())["records"]
        assert len(result) == artifact.rows
        return [row["id"] for row in result]


def uncommitted(key):
    with transaction() as db:
        assert not db.get(DatasetExport, key).filename
        assert "export_receipt" not in db.get(Job, key).execution_state
    assert not list((settings().artifact_dir / "exports").iterdir())


@pytest.mark.parametrize(("size", "limit", "revisions"), [
    (0, None, False), (1, None, False), (99, None, False), (100, None, False),
    (101, None, False), (200, None, False), (201, None, False),
    (201, 100, False), (201, 101, False), (0, 100, False), (4, None, True), (5, 3, True),
])
def test_exhausted_cursor_never_reads_another_page(records, monkeypatch, size, limit, revisions):
    query = {"sort": [{"field": "name", "direction": "desc"}], "limit": limit} if limit else None
    pair = records(size, query=query, include_revisions=revisions)
    pages = []

    @contextmanager
    def watched():
        with transaction() as db:
            @event.listens_for(db, "do_orm_execute")
            def note(stmt):
                if stmt.is_select and stmt.statement.column_descriptions[0]["entity"] is ExtractedRecord:
                    pages.append(True)
            yield db

    monkeypatch.setattr(exporter, "transaction", watched)
    exporter.export(*pair)
    wanted = [f"k{n:04}" for n in range(size)]
    if limit:
        wanted = wanted[::-1][:limit]
    assert check_file(pair[0]) == wanted
    # Bounded queries use one additional selection read up front. An
    # unbounded empty inventory requires one discovery read.
    step = 1 if revisions else 100
    assert len(pages) == (len(wanted) + step - 1) // step + bool(limit or not size)


def test_rows_outside_scope_are_not_a_short_final_page(records):
    key, token = records(201)
    with transaction() as db:
        job, artifact = db.get(Job, key), db.get(DatasetExport, key)
        artifact.options = {**artifact.options, "source_record_hashes": {"k0200": "200"}}
        exporter.bind_intent(job, artifact)
    exporter.export(key, token)
    assert check_file(key) == ["k0200"]


def after_progress(monkeypatch, key, apply):
    seen = []

    @contextmanager
    def watched():
        with transaction() as db:
            yield db
        if not seen:
            with transaction() as db:
                item = db.get(DatasetExport, key)
                if item.rows and item.bytes and not item.filename:
                    seen.append(item.rows)
                    apply(db, db.get(Job, key), item)

    monkeypatch.setattr(exporter, "transaction", watched)
    return seen


@pytest.mark.parametrize("fault", [
    "job", "stop", "control", "deadline", "lease", "slot", "identity", "site", "dataset", "options", "writer",
])
@pytest.mark.parametrize("size", [99, 100])
def test_changed_authority_after_last_progress_cannot_publish(records, monkeypatch, fault, size):
    key, token = records(size)
    stop = threading.Event()

    def revoke(db, job, item):
        if fault == "job":
            job.cancel_requested = True
        elif fault == "stop":
            stop.set()
        elif fault == "control":
            db.merge(AutomationControl(id=1, policy={"emergency_stop": True}))
        elif fault == "deadline":
            job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 1
        elif fault == "lease":
            job.lease_until = 0
        elif fault == "slot":
            db.get(Lease, f"execution:{key}").expires_at = 0
        elif fault == "identity":
            db.add(NetworkAssignment(job_id=key, token=token, user_agent="local",
                                     active=False, expires_at=time.time() + 10))
        elif fault == "site":
            db.get(Website, job.website_id).owner = "new-owner"
        elif fault == "dataset":
            db.get(Dataset, item.dataset_id).version += 1
        elif fault == "options":
            item.options = {**item.options, "columns": ["price"]}
        elif fault == "writer":
            job.execution_state = {**job.execution_state, "export_filename": "reassigned.json"}

    seen = after_progress(monkeypatch, key, revoke)
    with pytest.raises((InterruptedError, TimeoutError, ValueError)):
        exporter.export(key, token, stop)
    assert seen == [size]
    uncommitted(key)


def test_selected_record_remains_checked_on_following_page(records, monkeypatch):
    key, token = records(101, query={"limit": 101})

    def change(db, job, item):
        db.get(ExtractedRecord, "k0100").content_hash = "new"

    seen = after_progress(monkeypatch, key, change)
    with pytest.raises(ValueError, match="Query records changed"):
        exporter.export(key, token)
    assert seen == [100]
    uncommitted(key)


@pytest.mark.parametrize("revisions", [True, False])
def test_scope_lookahead_is_read_again_after_progress(records, monkeypatch, revisions):
    boundary = 1 if revisions else 100
    key, token = records(boundary + 1, include_revisions=revisions)
    last = f"k{boundary:04}"
    with transaction() as db:
        job, artifact = db.get(Job, key), db.get(DatasetExport, key)
        artifact.options = {**artifact.options, "source_record_hashes": {"k0000": "0", last: str(boundary)}}
        exporter.bind_intent(job, artifact)

    def change(db, job, item):
        db.get(ExtractedRecord, last).content_hash = "different"

    seen = after_progress(monkeypatch, key, change)
    with pytest.raises(ValueError, match="Task records changed"):
        exporter.export(key, token)
    assert seen == [1]
    uncommitted(key)


def after_close(monkeypatch, change):
    opening = Path.open

    @contextmanager
    def staged(path, file):
        with file:
            yield file
        change(path)

    def opened(path, mode="r", *args, **kwargs):
        file = opening(path, mode, *args, **kwargs)
        if mode == "xb" and path.parent == settings().artifact_dir / "exports":
            return staged(path, file)
        return file

    monkeypatch.setattr(Path, "open", opened)


@pytest.mark.parametrize("who", ["operator", "job"])
@pytest.mark.parametrize("release", ["resume", "stop", "synchronous"])
def test_pause_after_file_close_prevents_receipt_until_resume(records, monkeypatch, who, release):
    key, token = records()
    stop = threading.Event()
    waited = []

    def pause(db, paused):
        if who == "operator":
            db.merge(AutomationControl(id=1, policy={"paused": paused}))
        else:
            db.get(Job, key).pause_requested = paused

    def suspend(path):
        with transaction() as db:
            pause(db, True)

    def wait(seconds):
        assert seconds > 0 and not waited
        with transaction() as db:
            assert db.get(DatasetExport, key).filename is None
            assert "export_receipt" not in db.get(Job, key).execution_state
            # A waiting writer must have released its locks for this change.
            pause(db, False)
        waited.append(seconds)
        if release == "stop":
            stop.set()

    monkeypatch.setattr(stop, "wait", wait)
    after_close(monkeypatch, suspend)
    if release == "resume":
        exporter.export(key, token, stop)
        assert check_file(key) == [f"k{n:04}" for n in range(100)]
    else:
        with pytest.raises(InterruptedError):
            exporter.export(key, token, stop if release != "synchronous" else None)
        uncommitted(key)
    assert len(waited) == int(release != "synchronous")


def test_last_page_still_obeys_byte_limit(records, monkeypatch):
    key, token = records(101)
    monkeypatch.setattr(settings(), "extraction_max_export_bytes", 32)
    with pytest.raises(ValueError, match="operator size limit"):
        exporter.export(key, token)
    uncommitted(key)


def test_stop_during_final_receipt_flush_rolls_back(records, monkeypatch):
    key, token = records()
    stop = threading.Event()
    flush = publication.commit_fence

    def withdraw(*args, **kwargs):
        flush(*args, **kwargs)
        stop.set()

    monkeypatch.setattr(publication, "commit_fence", withdraw)
    with pytest.raises(InterruptedError):
        exporter.export(key, token, stop)
    assert stop.is_set()
    uncommitted(key)


@pytest.mark.parametrize("change", ["removed", "replaced"])
def test_late_target_change_never_gets_a_replacement_receipt(records, monkeypatch, change):
    key, token = records()
    root = settings().artifact_dir / "exports"
    target = root / "other.json"

    def invalidate(db, job, artifact):
        if change == "removed":
            db.delete(artifact)
        else:
            # A file recorded without the matching job receipt is ambiguous.
            target.write_bytes(b"[]")
            artifact.filename, artifact.bytes, artifact.rows = target.name, 2, 0

    seen = after_progress(monkeypatch, key, invalidate)
    with pytest.raises(InterruptedError, match="Export target changed"):
        exporter.export(key, token)
    assert seen == [100]
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, key).execution_state
        artifact = db.get(DatasetExport, key)
        if change == "removed":
            assert artifact is None and not list(root.iterdir())
        else:
            assert (artifact.filename, artifact.bytes, artifact.rows) == (target.name, 2, 0)
            assert list(root.iterdir()) == [target] and target.read_bytes() == b"[]"


@pytest.mark.parametrize("change", ["claim", "replace", "both", "missing", "stop"])
def test_receipt_and_cleanup_require_exclusive_file_identity(records, monkeypatch, change):
    key, token = records()
    stop = threading.Event()
    expected = {}

    def interrupt(path):
        if change == "missing":
            path.unlink()
            return
        content = path.read_bytes()
        if change != "claim":
            content = b"!" * len(content)
            pending = path.with_suffix(".part")
            pending.write_bytes(content)
            pending.replace(path)
        if change in {"claim", "both"}:
            with transaction() as db:
                db.get(DatasetExport, key).filename = path.name
        if change == "stop":
            stop.set()
        expected[path.name] = content

    after_close(monkeypatch, interrupt)
    with pytest.raises(InterruptedError):
        exporter.export(key, token, stop)
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, key).execution_state
        filename = db.get(DatasetExport, key).filename
        assert filename == (next(iter(expected)) if change in {"claim", "both"} else None)
    root = settings().artifact_dir / "exports"
    assert {p.name: p.read_bytes() for p in root.iterdir()} == expected


def test_replacement_during_receipt_flush_is_unresolved(records, monkeypatch):
    key, token = records()
    root = settings().artifact_dir / "exports"
    flush = publication.commit_fence

    def replace(*args, **kwargs):
        flush(*args, **kwargs)
        target, = root.iterdir()
        pending = target.with_suffix(".part")
        pending.write_bytes(b"[]")
        pending.replace(target)

    monkeypatch.setattr(publication, "commit_fence", replace)
    with pytest.raises(InterruptedError):
        exporter.export(key, token)
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, key).execution_state
        assert not db.get(DatasetExport, key).filename
    assert [p.read_bytes() for p in root.iterdir()] == [b"[]"]


def test_existing_generated_path_is_never_truncated(records, monkeypatch):
    pair = records()
    opening = Path.open
    collisions = []

    def intercept(path, mode="r", *args, **kwargs):
        if mode == "xb" and path.parent == settings().artifact_dir / "exports":
            path.write_bytes(b"reserved")
            collisions.append(path)
        return opening(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", intercept)
    with pytest.raises(FileExistsError):
        exporter.export(*pair)
    assert [p.read_bytes() for p in collisions] == [b"reserved"]
    with transaction() as db:
        assert "export_receipt" not in db.get(Job, pair[0]).execution_state


@pytest.mark.parametrize("legacy", [False, True])
async def test_expiring_old_delivery_cannot_remove_live_file(client, target, tmp_path, monkeypatch, legacy):
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)
    _, dataset = setup_dataset(client, target)
    if not legacy:
        monkeypatch.setattr(exporter, "uid", lambda: "repeated")

    async def deliver():
        res = client.post(f"/api/extraction/datasets/{dataset['id']}/exports", json={"format": "json"})
        assert res.status_code == 201
        pair = jobs.claim()
        assert pair[0] == res.json()["job_id"]
        await worker.execute(*pair)
        with transaction() as db:
            job, item = db.get(Job, pair[0]), db.get(DatasetExport, pair[0])
            assert job.status == "completed" and exporter.checked_snapshot(job, item)
            return pair[0], tmp_path / "exports" / item.filename

    old, previous = await deliver()
    previous.unlink()
    new, current = await deliver()
    if not legacy:
        assert current != previous
    with transaction() as db:
        expired = db.get(DatasetExport, old)
        if legacy:
            # Reproduce two preexisting database claims on a single path.
            expired.filename = current.name
        expired.expires_at = time.time() - 1
    with transaction() as db:
        exporter.cleanup(db)
    with transaction() as db:
        assert db.get(DatasetExport, old).filename is None
        assert exporter.checked_snapshot(db.get(Job, new), db.get(DatasetExport, new))
