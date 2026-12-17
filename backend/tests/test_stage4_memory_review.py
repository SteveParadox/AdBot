"""Local regressions for memory and learning integration."""

import time
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import privacy
from app.cognition.memory import embeddings, experience, service
from app.cognition.memory.schemas import Correction, Search
from app.cognition.memory.screening import safe
from app.cognition.skills import runtime
from app.config import settings
from app.db import AgentStep, AgentTask, Job, MemoryEntry, ResearchConversation, Website, transaction
from test_memory_experience import OWNER, SCOPE, add
from test_stage4_skill_mapping import API, GOAL, active, current, page, review, training


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)
    monkeypatch.setattr(settings(), "memory_context_tokens", 2000)
    monkeypatch.setattr(settings(), "memory_candidates", 10)


@pytest.fixture
def site():
    with transaction() as session:
        website = Website(name="Fixture", owner=OWNER, base_url="https://fixture.invalid/",
                          allowed_domains=["fixture.invalid"], configuration={})
        session.add(website)
        session.flush()
        return website.id


@pytest.mark.parametrize("register", [True, False])
def test_synthetic_redactions_apply_only_to_the_registering_test(register):
    marker = "example-warehouse-marker"
    if register:
        privacy.register_secrets([marker])
        with pytest.raises(ValueError, match="Sensitive"):
            safe(marker)
    else:
        safe(marker)


def change(session, row):
    return service.correct(session, SCOPE, row.id, Correction(
        revision=row.revision, content="Revised terminal dispatch window for the fleet.",
        reason="User updated the terminal timetable"))


def test_correction_preserves_source_expiry_and_temporal_end():
    with transaction() as session:
        end = time.time() + 3600
        service.policy(session, OWNER, lock=True).retention_days = 30
        row = add(session, "Terminal releases the fleet in the afternoon.", ttl_days=1, valid_until=end)
        new = change(session, row)
        assert new.expires_at <= row.expires_at
        assert new.valid_until == end
        assert not service.retrieve(session, SCOPE, Search(query="terminal", at=end))["items"]


def test_correction_preserves_source_job_and_conversation(site):
    task = current(site)
    with transaction() as session:
        conversation = ResearchConversation(owner=OWNER)
        session.add(conversation)
        session.flush()
        row = add(session, "Terminal dispatch begins at 10 am.", source_job_id=task, conversation_id=conversation.id)
        new = change(session, row)
        assert (new.source_job_id, new.conversation_id) == (task, conversation.id)
        assert service.forget(session, SCOPE, [row.id]) == 2
        assert session.get(MemoryEntry, new.id) is None


@pytest.mark.parametrize("offset", [-3600, 3600], ids=["past", "future"])
def test_correction_outside_current_period_keeps_noncurrent_validity(offset):
    with transaction() as session:
        start = time.time() + offset
        row = add(session, "A seasonal terminal timetable applies.", valid_from=start, valid_until=start + 60)
        new = change(session, row)
        assert (new.valid_from, new.valid_until) == (start, start + 60)
        assert not service.retrieve(session, SCOPE, Search(query="terminal"))["items"]
        selected = service.retrieve(session, SCOPE, Search(query="terminal", at=start + 30))["items"]
        assert [r["id"] for r in selected] == [new.id]


@pytest.mark.parametrize("state", ["expired", "superseded", "archived"])
def test_correction_does_not_revive_retired_rows(state):
    with transaction() as session:
        row = add(session, "Departures at the terminal begin at noon.")
        if state == "expired":
            row.expires_at = time.time() - 1
        elif state == "superseded":
            change(session, row)
        else:
            add(session, row.content, reference="updated bulletin")
            assert service.consolidate(session, SCOPE)["groups_merged"] == 1
            assert row.state == "archived"
        with pytest.raises(HTTPException) as caught:
            change(session, row)
        assert caught.value.status_code == 409


@pytest.mark.parametrize("needle", ["battery", "batteries", "Ångström"])
def test_lexical_candidate_cap_does_not_hide_whole_tokens(needle):
    with transaction() as session:
        source = add(session, f"Review the {needle} here.")
        for index in range(settings().memory_candidates):
            add(session, f"The batteryroom capacityroom {index} is separate.")
        query = "battery capacity" if needle.isascii() else "ångström capacity"
        result = service.retrieve(session, SCOPE, Search(query=query))
        assert [row["id"] for row in result["items"]] == [source.id]
        assert result["metrics"]["candidates"] <= settings().memory_candidates


@pytest.mark.parametrize("vector", [True, False], ids=["vector", "lexical"])
@pytest.mark.parametrize("disabled", ["operator", "task", "untyped", "cancelled"])
async def test_agent_opt_out_rechecked_before_recall_after_checkpoint(site, monkeypatch, disabled, vector):
    identifier = current(site)
    objective = "Review terminal dispatch requirements"
    with transaction() as session:
        add(session, "The terminal dispatch requirements changed.")
        if disabled == "operator":
            monkeypatch.setattr(settings(), "agent_memory_enabled", False)
        elif disabled == "cancelled":
            session.get(Job, identifier).cancel_requested = True
        else:
            session.get(AgentTask, identifier).options = {"memory_enabled": False if disabled == "task" else "false"}
    stub = AsyncMock(return_value=None)
    monkeypatch.setattr(embeddings, "provider", lambda: ("fake", None, "fixture"))
    monkeypatch.setattr(embeddings, "embed", stub)
    monkeypatch.setattr(settings(), "memory_vector_enabled", vector)
    result = await embeddings.recall(OWNER, site, objective, identifier)
    stub.assert_not_awaited()
    assert result["items"] == []


async def test_recall_rechecks_agent_after_embedding_await(site, monkeypatch):
    identifier = current(site)
    with transaction() as session:
        add(session, "The terminal dispatch requirements changed.")
    objective = "Review terminal dispatch requirements"
    assert (await embeddings.recall(OWNER, site, objective, identifier))["items"]

    async def revoke(_):
        with transaction() as session:
            session.get(AgentTask, identifier).options = {"memory_enabled": False}

    monkeypatch.setattr(embeddings, "provider", lambda: ("fake", None, "fixture"))
    monkeypatch.setattr(settings(), "memory_vector_enabled", True)
    stub = AsyncMock(side_effect=revoke)
    monkeypatch.setattr(embeddings, "embed", stub)
    assert not (await embeddings.recall(OWNER, site, objective, identifier))["items"]
    stub.assert_awaited_once()
    # Research recall has a separate operator/workspace gate.
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "agent_memory_enabled", False)
    assert (await embeddings.recall(OWNER, "workspace", objective))["items"]


def test_replayed_failure_counts_as_one_task_and_one_vote(site):
    identifier = current(site)
    with transaction() as session:
        job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
        job.status = "failed"
        job.execution_state = {"mapping_proposed": True, "failure": {"category": "verification"}}
        session.add(AgentStep(job_id=identifier, number=1, status="succeeded", observation={},
                              decision={"decision": "CAPTURE_RECORDS"},
                              outcome={"decision_origin": "reviewed_table_skill", "mapping_version": 1}))
        session.flush()
        for attempt in range(2):
            job.retry_count, task.prompt_tokens = attempt, (attempt + 1) * 10
            experience.record_failed(session, job, task)
        result = experience.summarize(session, service.Scope(OWNER, site))
        assert result["sample"] == 1
        group, = result["groups"]
        assert group["retries"] == 1 and group["tokens"] == 20
        only, = group["strategies"]
        assert not only["review_recommended"] and not group["suggestions"]


@pytest.mark.parametrize("defect", ["provenance", "outcome", "receipt", "contradictory_tokens"])
def test_inconsistent_restored_episode_cannot_count_as_verified_experience(site, defect):
    source = training(site)
    with transaction() as session:
        scope = service.Scope(OWNER, site)
        assert experience.summarize(session, scope)["sample"] == 1
        row = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == source))
        if defect == "provenance":
            row.provenance = []
        elif defect == "outcome":
            row.properties = {**row.properties, "outcome": "partial"}
        elif defect == "receipt":
            row.properties = {**row.properties, "worker_receipt": "unknown"}
        else:
            row.properties = {**row.properties, "input_tokens": "12", "output_tokens": "0", "tokens": "1"}
        session.flush()
        summary = experience.summarize(session, scope)
        assert summary["sample"] == 0


def detach_provenance(source):
    with transaction() as session:
        row = session.scalar(select(MemoryEntry).where(MemoryEntry.source_job_id == source))
        row.provenance = []


def test_restored_episode_without_provenance_cannot_promote(client, site):
    source = training(site)
    item, = client.get(API).json()["items"]
    detach_provenance(source)
    assert review(client, item).status_code in {404, 422}


def test_proposal_rechecks_restored_episode_provenance(client, site):
    item = active(client, site)
    identifier = current(site)
    observation, groups = page()
    proposal = runtime.propose(identifier, "active", GOAL, {}, observation, groups)
    assert proposal
    detach_provenance(item["source_job_id"])
    with transaction() as session, pytest.raises(ValueError):
        proposal.recheck(session, session.get(Job, identifier), GOAL, {}, observation, groups, proposal.decision)
    assert runtime.propose(current(site), "active", GOAL, {}, observation, groups) is None
