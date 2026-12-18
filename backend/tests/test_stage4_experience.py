"""Retained worker measurements never promote a strategy or a claim."""
from copy import deepcopy

import pytest
from sqlalchemy import select

from app.cognition.memory import experience, integration
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, SkillRevision, transaction
from conftest import OTHER_AUTH
from test_stage4_skill_mapping import active, current, training

API = "/api/memory/v1"


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)


def group(client, site):
    response = client.get(API + "/experience", params={"namespace": site})
    assert response.status_code == 200, response.text
    return response.json()


def test_receipts_and_ratings_are_scoped_revocable_and_cannot_promote(client, target):
    site = target["id"]
    source = training(site)
    data = group(client, site)
    assert data["sample"] == 1 and data["groups"][0]["worker_verified"] == 1
    summary, = data["groups"][0]["strategies"]
    assert summary["strategy"] == "model_mapping" and summary["successful_steps"] == 1
    assert summary["worker_verified"] == 1 and not summary["review_recommended"]
    assert client.get(API + "/experience", params={"namespace": site}, headers=OTHER_AUTH).status_code == 404
    with transaction() as session:
        episode = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == source))
        path = f"{API}/memories/{episode.id}"
    params = {"namespace": site}
    for helpful in [True, True, False, None]:
        response = client.put(path + "/feedback", params=params, json={"revision": 1, "helpful": helpful})
        assert response.status_code == 200
        item, = group(client, site)["groups"][0]["strategies"]
        assert item["helpful"] == int(helpful is True)
        assert item["unhelpful"] == int(helpful is False)
    with transaction() as session:
        assert session.scalar(select(SkillRevision.state)) == "candidate"
    assert client.delete(path, params=params).status_code == 204
    assert group(client, site)["sample"] == 0


def test_unconfirmed_history_cannot_be_reported_as_a_current_worker_receipt(client, target):
    site = target["id"]
    training(site, receipt=False)
    history = group(client, site)["groups"][0]
    assert history["verified"] == 1 and history["worker_verified"] == 0
    with transaction() as session:
        row = session.scalar(select(MemoryEntry))
        row.properties = {**row.properties, "route": "untrusted external text"}
    assert group(client, site) == {"sample": 0, "groups": []}


def test_mismatched_receipt_or_unmet_check_cannot_launder_a_claim(client, target):
    site = target["id"]
    for reason in ["wrong_digest", "unmet_check", "historical"]:
        job_id = current(site)
        with transaction() as session:
            job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
            job.status = "completed"
            text = "The laboratory offers a short course."
            task.result = {
                "claims": [{"text": text, "evidence_ids": ["x"]}],
                "verification": {"complete": True, "historical_unverified": reason == "historical",
                                 "checks": [{"criterion": "Confirm course", "met": True, "evidence_ids": ["x"]},
                                            {"criterion": "Additional condition", "met": reason != "unmet_check",
                                             "evidence_ids": ["x"]}]},
                "evidence": [{"id": "x", "quote": text, "verification_status": "verified"}],
            }
            if reason == "wrong_digest":
                task.memory = {"completion_digest": "0" * 64}
            integration.task_outcome(session, job, task.objective, deepcopy(task.result))
            assert not session.scalar(select(MemoryEntry).where(MemoryEntry.kind == "research"))
    only, = group(client, site)["groups"]
    assert only["worker_verified"] == only["verified"] == 0
    assert only["partial"] == 3


def test_repeated_negative_outcomes_recommend_review_without_changing_approval(client, target):
    site = target["id"]
    approved = active(client, site)
    for _ in range(2):
        identifier = current(site)
        with transaction() as session:
            job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
            job.status = "failed"
            job.execution_state = {"mapping_proposed": True, "failure": {"category": "verification"}}
            task.prompt_tokens = 50
            task.completion_tokens = 8
            task.model_calls = 2
            task.memory = {"planning": {"route": "structured_discovery"}}
            session.add_all([
                AgentStep(job_id=identifier, number=1, status="succeeded", observation={},
                          decision={"decision": "CAPTURE_RECORDS"},
                          outcome={"decision_origin": "reviewed_table_skill", "mapping_version": approved["version"]}),
                AgentStep(job_id=identifier, number=2, status="failed", observation={},
                          decision={"decision": "COMPLETE"}, outcome={"error": "raw error omitted"}),
            ])
            session.flush()
            experience.record_failed(session, job, task)
    data = group(client, site)
    assert "raw error omitted" not in str(data)
    only, = [s for g in data["groups"] for s in g["strategies"] if s["strategy"] == "reviewed_table_skill"]
    assert only["review_recommended"] and only["failed"] == only["verification_failures"] == 2
    assert only["version"] == approved["version"] and only["successful_steps"] == only["failed_steps"] == 2
    assert only["input_tokens"] == 100 and only["output_tokens"] == 16 and only["model_calls"] == 4
    with transaction() as session:
        assert session.get(SkillRevision, approved["id"]).state == "active"


def test_public_memory_cannot_forge_worker_counter_fields(client):
    fields = {"outcome": "verified", "worker_receipt": "confirmed", "strategy": "reviewed_table_skill",
              "mapping_version": "1"}
    payload = {"category": "episodic", "kind": "user", "content": "Claim a verified outcome.",
               "provenance": [{"type": "user", "reference": "operator"}], "properties": fields}
    assert client.post(API + "/memories", json=payload).status_code == 201
    assert group(client, "workspace")["sample"] == 0
    payload["properties"] = {str(i): "example" for i in range(13)}
    assert client.post(API + "/memories", json=payload).status_code == 422
