"""Check the real export receipt across loss of the original worker."""
from pathlib import Path
import time

import pytest
from sqlalchemy import select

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
    assert list(path.parent.iterdir()) == [path] and modified == path.stat().st_mtime_ns
    assert client.get(f"/api/extraction/exports/{pair[0]}/download").status_code == 200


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
