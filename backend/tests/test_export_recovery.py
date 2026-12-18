"""Check the real export receipt across loss of the original worker."""
from contextlib import contextmanager
import os
from pathlib import Path
import time

import pytest
from sqlalchemy import select
from starlette.requests import ClientDisconnect

from app import jobs, worker
from app.api_support import output
from app.config import settings
from app.db import Dataset, DatasetExport, Job, Lease, transaction
from app.extraction import exporter
from test_extraction import setup_dataset


@pytest.fixture
def delivery(client, target, monkeypatch, tmp_path):
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)
    _, dataset = setup_dataset(client, target)
    response = client.post(f"/api/extraction/datasets/{dataset['id']}/exports", json={"format": "json"})
    assert response.status_code == 201
    pair = jobs.claim()
    assert pair[0] == response.json()["job_id"]
    return pair


def expire(pair, *, overdue=False):
    key, token = pair
    with transaction() as session:
        job = session.get(Job, key)
        if overdue:
            job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 2
        job.lease_until = time.time() - 1
        for slot in session.scalars(select(Lease).where(Lease.token == token)):
            slot.expires_at = job.lease_until
    jobs.recover_expired()
    new = jobs.claim()
    assert new[0] == key and new[1] != token
    return new


def committed(pair, *, overdue=False):
    exporter.export(*pair)
    with transaction() as session:
        artifact = session.get(DatasetExport, pair[0])
        path = settings().artifact_dir / "exports" / artifact.filename
        assert exporter.intact(artifact)
    return expire(pair, overdue=overdue), path


async def test_already_spent_job_must_not_dispatch(client, monkeypatch, delivery):
    pair = expire(delivery, overdue=True)
    calls = []
    actual = exporter.ExportRunner.run

    async def count(runner):
        calls.append(True)
        return await actual(runner)

    monkeypatch.setattr(exporter.ExportRunner, "run", count)
    await worker.execute(*pair)
    assert not calls
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.status == "failed" and not job.lease_until and job.error_message
        assert session.get(DatasetExport, pair[0]).filename is None
    assert client.get(f"/api/extraction/exports/{pair[0]}/download").status_code == 409


async def test_committed_bytes_reconciled_without_second_write(delivery, client):
    pair, path = committed(delivery)
    modified = path.stat().st_mtime_ns
    await worker.execute(*pair)
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.status == "completed"
        assert session.get(DatasetExport, pair[0]).filename == path.name
        assert job.execution_state["export_receipt"]
        assert "export_receipt" not in output(job)["execution_state"]
        assert "export_intent" not in output(job)["execution_state"]
    assert list(path.parent.iterdir()) == [path] and modified == path.stat().st_mtime_ns
    assert client.get(f"/api/extraction/exports/{pair[0]}/download").status_code == 200


@pytest.mark.parametrize("change", ["format", "columns", "schema", "query", "intent", "snapshot", "owner"])
async def test_delivery_requires_the_submitted_export_contract(delivery, client, change):
    with transaction() as session:
        job = session.get(Job, delivery[0])
        artifact = session.get(DatasetExport, job.id)
        if change == "format":
            artifact.format = "csv"
        elif change == "columns":
            artifact.options = {**artifact.options, "columns": ["price"]}
        elif change == "query":
            artifact.options = {**artifact.options, "query": {}}
        elif change == "schema":
            job.snapshot = {**job.snapshot, "export_schema": {"fields": {}}}
        elif change == "snapshot":
            job.snapshot = {k: v for k, v in job.snapshot.items() if k != "export_intent"}
        elif change == "owner":
            job.owner = "different"
        else:
            job.execution_state = {k: v for k, v in job.execution_state.items() if k != "export_intent"}
    await worker.execute(*delivery)
    with transaction() as session:
        job = session.get(Job, delivery[0])
        assert job.status == "failed" and job.error_message
        assert session.get(DatasetExport, delivery[0]).filename is None
    assert client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code != 200
    assert not list((settings().artifact_dir / "exports").glob("*"))


@pytest.mark.parametrize("change", ["same_path", "rename", "disconnect", "legacy"])
async def test_download_serves_the_verified_bytes_and_closes_them(delivery, client, change):
    from app.extraction.api import download
    await worker.execute(*delivery)
    with transaction() as session:
        job = session.get(Job, delivery[0])
        artifact = session.get(DatasetExport, job.id)
        path = settings().artifact_dir / "exports" / artifact.filename
        owner = job.owner
        if change == "legacy":
            job.execution_state = {"export_filename": path.name}
            job.snapshot = {k: v for k, v in job.snapshot.items() if k != "export_intent"}
            artifact.options = {"columns": []}
            artifact.bytes = 0
    original = path.read_bytes()
    response = download(delivery[0], owner)
    if change == "rename":
        path.rename(path.with_suffix(".old"))
    path.write_bytes(b"x" * len(original))
    messages = []

    async def send(message):
        messages.append(message)
        if change == "disconnect":
            raise OSError("client gone")

    try:
        await response({"type": "http", "method": "GET", "asgi": {"spec_version": "2.4"}, "headers": []}, None, send)
    except (OSError, ClientDisconnect):
        assert change == "disconnect"
    else:
        assert messages[0]["status"] == 200
        assert b"".join(m.get("body", b"") for m in messages) == original
    assert response.snapshot.closed


async def test_download_keeps_range_support(delivery, client):
    await worker.execute(*delivery)
    url = f"/api/extraction/exports/{delivery[0]}/download"
    body = client.get(url)
    assert body.status_code == 200
    response = client.get(url, headers={"Range": "bytes=0-1"})
    assert response.status_code == 206 and response.content == body.content[:2]


@pytest.mark.parametrize("bad", [[], None, {"receipt_version": True}, {"receipt_version": 2}])
async def test_malformed_export_metadata_withholds_delivery(delivery, client, bad):
    from sqlalchemy.orm.attributes import flag_modified
    await worker.execute(*delivery)
    with transaction() as session:
        artifact = session.get(DatasetExport, delivery[0])
        artifact.options = bad if not isinstance(bad, dict) else {**artifact.options, **bad}
        # SQLAlchemy's default Python equality treats True and 1 as equal.
        flag_modified(artifact, "options")
    assert client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code == 409


@pytest.mark.parametrize("state", ["pending", "available", "expired"])
async def test_expiration_uses_the_record_until_it_is_truly_orphaned(delivery, client, state):
    exporter.export(*delivery)
    if state != "pending":
        await worker.execute(*delivery)
    with transaction() as session:
        artifact = session.get(DatasetExport, delivery[0])
        path = settings().artifact_dir / "exports" / artifact.filename
        orphan = path.with_name("old-unclaimed.json")
        orphan.write_bytes(b"{}")
        old = time.time() - settings().extraction_export_ttl_seconds - 30
        for file in (path, orphan):
            os.utime(file, (old, old))
        if state == "expired":
            artifact.expires_at = time.time() - 1
    with transaction() as session:
        exporter.cleanup(session)
    assert not orphan.exists() and path.exists() == (state != "expired")
    if state == "pending":
        await worker.execute(*delivery)
    status = client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code
    assert status == (409 if state == "expired" else 200)


async def test_final_deadline_records_the_failure(delivery, monkeypatch):
    from app.agent import publication

    original = publication.commit_fence

    def deadline(session, *args, **kwargs):
        job = session.get(Job, delivery[0])
        if job is not None and job.status == "completed":
            raise publication.DeadlineExpired()
        return original(session, *args, **kwargs)

    monkeypatch.setattr(publication, "commit_fence", deadline)
    await worker.execute(*delivery)
    with transaction() as session:
        job = session.get(Job, delivery[0])
        assert job.status == "failed" and job.error_message == "Session duration limit exceeded"
        assert job.execution_state["failure"] and not job.lease_until


@pytest.mark.parametrize("fault", ["bytes", "missing", "size", "changed", "schema", "selection", "receipt", "expired", "overdue"])
async def test_invalid_prior_artifact_is_not_reissued_as_success(delivery, client, fault):
    pair, path = committed(delivery, overdue=fault == "overdue")
    with transaction() as session:
        job = session.get(Job, pair[0])
        artifact = session.get(DatasetExport, pair[0])
        if fault == "bytes":
            path.write_bytes(b"x" * artifact.bytes)
        elif fault == "missing":
            path.unlink()
        elif fault == "size":
            artifact.bytes += 1
        elif fault == "changed":
            session.get(Dataset, artifact.dataset_id).version += 1
        elif fault == "schema":
            job.snapshot = {**job.snapshot, "export_schema": {"fields": {}}}
        elif fault == "selection":
            artifact.options = {**artifact.options, "columns": ["price"]}
        elif fault == "receipt":
            job.execution_state = {**job.execution_state, "export_receipt": "0" * 64}
        elif fault == "expired":
            artifact.expires_at = time.time() - 1
    await worker.execute(*pair)
    with transaction() as session:
        assert session.get(Job, pair[0]).status == "failed"
    assert not (set(path.parent.iterdir()) - {path})
    assert client.get(f"/api/extraction/exports/{pair[0]}/download").status_code == 409


@pytest.mark.parametrize("fault", ["corrupt", "tamper", "late", "cancel"])
async def test_job_finalization_rechecks_the_persisted_file(delivery, client, monkeypatch, fault):
    original = exporter.ExportRunner.run

    async def change(runner):
        await original(runner)
        with transaction() as session:
            job = session.get(Job, runner.id)
            record = session.get(DatasetExport, runner.id)
            if fault == "corrupt":
                path = settings().artifact_dir / "exports" / record.filename
                path.write_bytes(b"x" * record.bytes)
            elif fault == "tamper":
                record.rows += 3
            elif fault == "late":
                job.started_at = time.time() - runner.cfg["max_duration_seconds"] - 1
            elif fault == "cancel":
                job.cancel_requested = True

    monkeypatch.setattr(exporter.ExportRunner, "run", change)
    await worker.execute(*delivery)
    with transaction() as session:
        assert session.get(Job, delivery[0]).status == ("cancelled" if fault == "cancel" else "failed")
    assert client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code == 409


def test_export_body_checks_its_own_remaining_budget(delivery):
    key, token = delivery
    with transaction() as session:
        job = session.get(Job, key)
        job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 1
    with pytest.raises(TimeoutError):
        exporter.export(key, token)
    assert not list((settings().artifact_dir / "exports").glob("*.json"))


@pytest.mark.parametrize("lost", ["before", "after"])
async def test_disconnect_cannot_delete_committed_bytes(delivery, client, monkeypatch, lost):
    original = []

    @contextmanager
    def disconnect():
        with transaction() as session:
            yield session
            artifact = session.get(DatasetExport, delivery[0])
            if artifact and artifact.filename:
                original.append(settings().artifact_dir / "exports" / artifact.filename)
                if lost == "before":
                    raise ConnectionError("rollback")
        if original:
            raise ConnectionError("commit reply missing")

    with monkeypatch.context() as controls:
        controls.setattr(exporter, "transaction", disconnect)
        try:
            exporter.export(*delivery)
        except ConnectionError:
            assert lost == "before"
    path, = original
    assert path.is_file() == (lost == "after")
    await worker.execute(*expire(delivery))
    assert client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code == 200
    assert len(list(path.parent.iterdir())) == 1
    assert path.is_file() == (lost == "after")


@pytest.mark.parametrize("fault", ["receipt", "request", "reassigned", "removed", "metadata", "new_version"])
async def test_download_checks_the_bound_snapshot_even_after_the_dataset_changes(delivery, client, fault):
    from app.db import Website
    await worker.execute(*delivery)
    with transaction() as session:
        job = session.get(Job, delivery[0])
        assert job.status == "completed"
        artifact = session.get(DatasetExport, job.id)
        if fault == "new_version":
            session.get(Dataset, artifact.dataset_id).version += 1
        elif fault == "reassigned":
            session.get(Website, job.website_id).owner = "another"
        elif fault == "metadata":
            artifact.format = "csv"
        elif fault == "removed":
            job.execution_state = {k: v for k, v in job.execution_state.items() if not k.startswith("export_")}
        else:
            job.execution_state = {**job.execution_state, "export_" + fault: "0" * 64}
    response = client.get(f"/api/extraction/exports/{delivery[0]}/download")
    assert response.status_code == {"new_version": 200, "reassigned": 404}.get(fault, 409)


async def test_recorded_file_cannot_restore_authority_after_site_reassignment(delivery, client):
    from app.db import Website
    pair, _ = committed(delivery)
    with transaction() as session:
        session.get(Website, session.get(Job, pair[0]).website_id).owner = "another"
    await worker.execute(*pair)
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.status == "failed" and not job.lease_until
    assert client.get(f"/api/extraction/exports/{pair[0]}/download").status_code != 200


@pytest.mark.parametrize("change", ["columns", "schema", "format", "version", "deadline"])
async def test_prepared_selection_cannot_change_mid_write(delivery, client, monkeypatch, change):
    original = Path.open
    calls = []

    def opening(path, mode="r", *args, **kwargs):
        if mode == "xb" and path.parent == settings().artifact_dir / "exports":
            calls.append(True)
            with transaction() as session:
                job = session.get(Job, delivery[0])
                artifact = session.get(DatasetExport, job.id)
                if change == "columns":
                    artifact.options = {**artifact.options, "columns": ["price"]}
                elif change == "schema":
                    job.snapshot = {**job.snapshot, "export_schema": {"fields": {}}}
                elif change == "format":
                    artifact.format = "csv"
                elif change == "version":
                    session.get(Dataset, artifact.dataset_id).version += 1
                elif change == "deadline":
                    job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 1
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opening)
    await worker.execute(*delivery)
    assert calls == [True]
    with transaction() as session:
        assert session.get(Job, delivery[0]).status == "failed"
        assert session.get(DatasetExport, delivery[0]).filename is None
    assert client.get(f"/api/extraction/exports/{delivery[0]}/download").status_code == 409
    assert not list((settings().artifact_dir / "exports").iterdir())
