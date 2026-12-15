import csv
import io
import json

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import ExtractedRecord, Job, Lease, transaction
from app.extraction.persistence import finish, save_page
from app.jobs import claim
from app.worker import execute
from conftest import OTHER_AUTH
from test_extraction import setup_dataset, normalized


def interrupted(client, target, monkeypatch, status="failed", valid=True):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    _, dataset = setup_dataset(client, target)
    response = client.post("/api/agent/tasks", json={
        "website_id": target["id"], "dataset_id": dataset["id"],
        "objective": "Export the full inventory as JSON including price and name.",
    })
    assert response.status_code == 201, response.text
    identifier, token = claim()
    bad = normalized()
    bad["errors"] = ["Missing price"]
    rows = [normalized(name="=Formula")] if valid else []
    save_page(identifier, token, "https://example.org/catalog", [*rows, bad], truncated=True)
    with transaction() as session:
        source = session.get(Job, identifier)
        source.lease_until = 0
        source.status = status
        source.execution_state = {**source.execution_state, "failure": {"category": "timeout"}}
        for lease in session.scalars(select(Lease).where(Lease.token == token)):
            lease.expires_at = 0
        finish(session, source)
    return f"/api/extraction/datasets/{dataset['id']}", identifier


@pytest.mark.parametrize("kind", ["json", "csv"])
async def test_partial_export_uses_new_job_and_preserves_source_status(client, target, monkeypatch, kind):
    base, source = interrupted(client, target, monkeypatch)
    assert client.get(base + "/runs").json()["items"][0]["partial_export_available"]
    data = {"format": kind, "partial_job_id": source}
    assert client.post(base + "/exports", json=data, headers=OTHER_AUTH).status_code == 404
    assert client.post(base + "/exports", json={**data, "include_revisions": True}).status_code == 422
    response = client.post(base + "/exports", json=data)
    assert response.status_code == 201, response.text
    delivery = response.json()["job_id"]
    assert delivery != source
    job, token = claim()
    assert job == delivery
    await execute(job, token)
    path = f"/api/extraction/exports/{job}/download"
    assert client.get(path, headers=OTHER_AUTH).status_code == 404
    result = client.get(path)
    assert result.status_code == 200, result.text
    assert "partial-dataset-" in result.headers["content-disposition"]
    if kind == "json":
        assert len(result.json()["records"]) == 1
        metadata = result.json()["partial"]
    else:
        rows = list(csv.DictReader(io.StringIO(result.text)))
        assert len(rows) == 1 and rows[0]["name"] == "'=Formula"
        assert json.loads(rows[0]["__adbot_provenance"])["source_url"] == "https://example.org/catalog"
        metadata = json.loads(rows[0]["__adbot_partial"])
    assert metadata["status"] == "partial" and metadata["termination"] == "timeout"
    assert metadata["captured"] == metadata["invalid"] == metadata["observations"] == 1
    assert metadata["truncated"] and metadata["source_job_id"] == source
    assert client.get(f"/api/jobs/{source}").json()["status"] == "failed"


@pytest.mark.parametrize("status,valid", [("cancelled", True), ("failed", False), ("completed", True)])
def test_partial_requires_failed_task_with_valid_capture(client, target, monkeypatch, status, valid):
    base, source = interrupted(client, target, monkeypatch, status, valid)
    assert client.post(base + "/exports", json={"partial_job_id": source}).status_code == 409


async def test_changed_record_cannot_replace_task_capture(client, target, monkeypatch):
    base, source = interrupted(client, target, monkeypatch)
    delivery = client.post(base + "/exports", json={"partial_job_id": source}).json()["job_id"]
    with transaction() as session:
        session.scalar(select(ExtractedRecord)).content_hash = "0" * 64
    await execute(*claim())
    assert client.get(f"/api/extraction/exports/{delivery}/download").status_code == 409


async def test_changed_dataset_schema_hides_unavailable_partial_export(client, target, monkeypatch):
    from app.db import Dataset
    from test_extraction import definition

    base, source = interrupted(client, target, monkeypatch)
    queued = client.post(base + "/exports", json={"partial_job_id": source}).json()["job_id"]
    with transaction() as session:
        version = session.get(Dataset, base.split("/")[-1]).version
    schema = client.post("/api/extraction/schemas", json={"definition": definition()}).json()
    client.patch(base, json={"name": "Catalog", "website_id": target["id"], "schema_id": schema["id"],
                             "options": {}, "expected_version": version}).raise_for_status()
    assert client.post(base + "/exports", json={"partial_job_id": source}).status_code == 409
    assert not client.get(base + "/runs").json()["items"][0]["partial_export_available"]
    await execute(*claim())
    assert client.get(f"/api/extraction/exports/{queued}/download").status_code == 409
