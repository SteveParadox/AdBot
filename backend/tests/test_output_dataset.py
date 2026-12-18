"""Database-backed output gates. All data and verifier votes are synthetic."""
from copy import deepcopy
import hashlib

import pytest
from sqlalchemy import select

from app.agent.claim_review import completion_digest, publishable
from app.agent.outcomes import receipt_for
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentTask, DatasetExport, ExtractedRecord, ExtractionRun, Job, Website, transaction
from app.extraction.engine import process_record
from app.extraction.persistence import save_page
from app.jobs import claim
from app.schemas import TargetConfig
from app.worker import execute
from conftest import KEY
from test_extraction import definition, normalized, setup_dataset


URL = "https://example.org/catalog"
EXHAUSTIVE = "Collect all products including name and price."


def seeded(client, monkeypatch, *, objective=EXHAUSTIVE, criteria=None, mode="valid", options=None, schema=None):
    # Admit the configured workflow. No model is invoked in these tests.
    monkeypatch.setattr(settings(), "ai_provider", "local")
    # Register synthetic data locally without the website API's DNS validation.
    with transaction() as session:
        site = Website(name="Synthetic products", base_url=URL, allowed_domains=["example.org"],
                       configuration=TargetConfig().model_dump(), owner=hashlib.sha256(KEY.encode()).hexdigest())
        session.add(site)
        session.flush()
        target = {"id": site.id}
    _, dataset = setup_dataset(client, target, options, schema)
    response = client.post("/api/agent/tasks", json={
        "website_id": target["id"], "dataset_id": dataset["id"], "memory_enabled": False,
        "objective": objective, "success_criteria": criteria or [],
    })
    assert response.status_code == 201, response.text
    identifier, token = claim()
    rows = [product(URL, schema, None if mode == "missing" else "$12.30")]
    if mode == "invalid":
        rows.append(normalized(price="not a price"))
    save_page(identifier, token, URL, rows, truncated=mode == "truncated")
    return identifier, token


def product(url, schema=None, price="$12.30"):
    return process_record({"name": "Orion", "price": price, "product_url": "/product/1"}, schema or definition(), url)


def receipt(identifier, result=None):
    with transaction() as session:
        task, job = session.get(AgentTask, identifier), session.get(Job, identifier)
        return receipt_for(task, job, result or {"claims": [{"text": "Data captured"}]}, publishable=True)


def test_equal_duplicate_on_another_page_keeps_its_first_verified_source(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch)
    second = URL + "/2"
    save_page(identifier, token, second, [product(second)])
    verdict = receipt(identifier)
    assert verdict["outcome"] == "verified_complete" and verdict["verified_count"] == 1
    with transaction() as session:
        assert session.scalar(select(ExtractedRecord)).provenance["source_url"] == URL
        assert session.get(ExtractionRun, identifier).pages == 2


@pytest.mark.parametrize("policy", ["skip", "review"])
def test_conflicting_observation_suppressed_by_dataset_policy_invalidates_previous_proof(client, monkeypatch, policy):
    identifier, token = seeded(client, monkeypatch, options={"duplicate_policy": policy})
    save_page(identifier, token, URL, [product(URL, price="$123")])
    verdict = receipt(identifier)
    assert verdict["outcome"] != "verified_complete" and verdict["verified_count"] == 0
    assert "extraction_partial" in verdict["missing"]
    with transaction() as session:
        assert session.scalar(select(ExtractedRecord)).data["price"] == "12.30"


def test_ignored_field_change_on_the_same_page_cannot_reuse_an_earlier_price(client, monkeypatch):
    schema = {**definition(), "ignored_change_fields": ["price"]}
    identifier, token = seeded(client, monkeypatch, schema=schema)
    assert receipt(identifier)["outcome"] == "verified_complete"
    save_page(identifier, token, URL, [product(URL, schema, "$123")])
    verdict = receipt(identifier)
    assert verdict["outcome"] != "verified_complete" and "extraction_partial" in verdict["missing"]


def test_repeating_an_old_value_cannot_clear_a_pending_duplicate_review(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch, options={"duplicate_policy": "review"},
                               objective="List 1 product. Include name and price.")
    second, third = URL + "/2", URL + "/3"
    save_page(identifier, token, second, [product(second, price="$123")])
    save_page(identifier, token, third, [product(third)])
    verdict = receipt(identifier)
    assert verdict["outcome"] != "verified_complete" and verdict["verified_count"] == 0
    retained_count = AgentRunner(identifier, token).dataset_count()
    assert retained_count == 0


def test_revision_policy_still_accepts_the_record_it_really_updated(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch, options={"duplicate_policy": "revision"})
    second = URL + "/2"
    save_page(identifier, token, second, [product(second, price="$123.00")])
    verdict = receipt(identifier)
    assert verdict["outcome"] == "verified_complete" and verdict["verified_count"] == 1
    with transaction() as session:
        row = session.scalar(select(ExtractedRecord))
        assert row.data["price"] == "123.00" and row.provenance["source_url"] == second


@pytest.mark.parametrize("mode", ["invalid", "truncated", "partial", "zero_pages", "failed"])
def test_partial_extraction_cannot_discharge_exhaustive_objective(client, monkeypatch, mode):
    identifier, token = seeded(client, monkeypatch, mode=mode)
    with transaction() as session:
        run = session.get(ExtractionRun, identifier)
        if mode in {"partial", "failed"}:
            run.status = mode
        if mode == "zero_pages":
            run.pages = 0
    agent = AgentRunner(identifier, token)
    with pytest.raises(ValueError, match="Partial or truncated"):
        agent.dataset_count()
    verdict = receipt(identifier)
    assert verdict["outcome"] != "verified_complete"
    assert set(verdict["missing"]) & {"extraction_failed", "extraction_partial"}


def test_exhaustive_criterion_cannot_be_replaced_by_count(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch, objective="List 1 product.",
                               criteria=["Return the entire dataset."], mode="truncated")
    with pytest.raises(ValueError, match="Partial or truncated"):
        AgentRunner(identifier, token).dataset_count()
    assert "extraction_partial" in receipt(identifier)["missing"]


def test_valid_bounded_subset_survives_incomplete_wider_inventory(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch, objective="List 1 product. Include Name and Price.",
                               mode="truncated")
    assert AgentRunner(identifier, token).dataset_count() == 1
    verdict = receipt(identifier)
    assert verdict["outcome"] == "verified_complete" and verdict["verified_count"] == 1


@pytest.mark.parametrize("mutation", [
    "data", "hash", "status", "outside", "same_origin", "dataset", "schema", "deleted", "receipts",
])
def test_terminal_scope_is_read_from_the_live_run_not_the_proposal(client, monkeypatch, mutation):
    identifier, token = seeded(client, monkeypatch)
    agent = AgentRunner(identifier, token)
    assert agent.dataset_count() == 1 and not agent.dataset_review(True).missing
    assert receipt(identifier)["outcome"] == "verified_complete"
    with transaction() as session:
        row = session.scalar(select(ExtractedRecord))
        if mutation == "data":
            row.data = {**row.data, "price": "12345.00"}
        elif mutation == "hash":
            row.content_hash = "f" * 64
        elif mutation == "status":
            row.status = "missing"
        elif mutation in {"outside", "same_origin"}:
            url = "https://other.invalid/" if mutation == "outside" else URL + "/other"
            row.provenance = {**row.provenance, "source_url": url}
        elif mutation == "receipts":
            job = session.get(Job, identifier)
            job.execution_state = {**job.execution_state, "agent_record_receipts": {}}
        elif mutation == "deleted":
            session.delete(session.get(ExtractionRun, identifier))
        else:
            job = session.get(Job, identifier)
            job.snapshot = {**job.snapshot, "extraction": {**job.snapshot["extraction"], mutation + "_id": "other"}}
    assert receipt(identifier)["outcome"] != "verified_complete"


def test_required_optional_field_cannot_be_null(client, monkeypatch):
    identifier, token = seeded(client, monkeypatch, mode="missing")
    assert AgentRunner(identifier, token).dataset_review(True).missing == ("required_fields",)
    assert "required_fields" in receipt(identifier)["missing"]


@pytest.mark.parametrize("mutation", ["bytes", "url", "rows", "columns", "selected", "query"])
def test_export_columns_and_fenced_content_are_rechecked_at_publication(client, monkeypatch, mutation):
    identifier, _ = seeded(client, monkeypatch, objective="Export all products as CSV including name and price.")
    payload = b"name,price,product_url\nOrion,12.30,https://example.org/product/1\n"
    root = settings().artifact_dir / "exports"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{identifier}.csv"
    path.write_bytes(payload)
    with transaction() as session:
        job = session.get(Job, identifier)
        scope = job.execution_state["agent_record_scope"]
        session.add(DatasetExport(job_id=identifier, dataset_id=job.snapshot["extraction"]["dataset_id"],
                                  format="csv", rows=1, filename=path.name, bytes=len(payload), expires_at=9999999999,
                                  options={"source_record_hashes": scope,
                                           "content_sha256": hashlib.sha256(payload).hexdigest()}))
    result = {"claims": [{"text": "Dataset prepared"}], "artifact": {
        "job_id": identifier, "format": "csv", "download_url": f"/api/extraction/exports/{identifier}/download",
    }}
    assert receipt(identifier, result)["outcome"] == "verified_complete"
    with transaction() as session:
        export = session.get(DatasetExport, identifier)
        if mutation == "bytes":
            path.write_bytes(payload.replace(b"Orion", b"Other"))
        elif mutation == "url":
            result["artifact"]["download_url"] = "/api/extraction/exports/other/download"
        elif mutation == "rows":
            export.rows = 100
        elif mutation == "columns":
            export.options = {**export.options, "columns": ["name"]}
        elif mutation == "query":
            export.options = {**export.options, "query": {"limit": 1}}
        else:
            export.options = {**export.options, "selected_record_hashes": {"removed": "f" * 64}}
    assert receipt(identifier, result)["outcome"] != "verified_complete"


@pytest.mark.parametrize("mode,expected", [("valid", "completed"), ("truncated", "failed"), ("missing", "failed")])
async def test_worker_rejects_an_otherwise_publishable_partial_footprint(client, monkeypatch, mode, expected):
    """Replace only the browser proposal. The real lease and worker publication run."""
    identifier, token = seeded(client, monkeypatch, mode=mode)

    async def optimistic(self):
        quote = "The observed product name is Orion."
        observation = {"id": "p1", "step_id": 1, "url": URL, "quote": quote, "verification_status": "verified"}
        result = {"claims": [{"text": quote, "evidence_ids": ["p1"]}], "evidence": [observation],
                  "verification": {"complete": True, "checks": [
                      {"criterion": EXHAUSTIVE, "met": True, "evidence_ids": ["p1"]}]}}
        memory = deepcopy(self.memory)
        memory.update(evidence=[observation], completion_digest=completion_digest(result))
        for node in memory["planning"]["plan"]["subtasks"]:
            node["status"] = "completed"
        assert publishable(result, memory, require_receipt=True)
        with transaction() as session:
            session.get(AgentTask, self.id).memory = memory
        self.verified_result = result

    monkeypatch.setattr(AgentRunner, "run", optimistic)
    await execute(identifier, token)
    with transaction() as session:
        job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
        assert job.status == expected, job.error_message
        assert (job.execution_state["objective_outcome"]["outcome"] == "verified_complete") == (mode == "valid")
        assert bool(task.result) == (mode == "valid")
