"""Follow-up retention, recovery and source adjudication regressions."""

import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.agent import runner
from app.agent.memory import save_memory
from app.agent.outcomes import receipt_for
from app.cognition.memory import embeddings, integration, restore, service
from app.cognition.memory.schemas import Correction, Search
from app.cognition.skills import runtime
from app.config import settings
from app.db import AgentMemory, AgentTask, Job, Website, transaction
from test_memory_experience import OWNER, SCOPE, add
from test_stage4_skill_mapping import API, GOAL, active, current, page, review, training


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", True)


@pytest.fixture
def site():
    with transaction() as session:
        website = Website(name="Fixture", owner=OWNER, base_url="https://fixture.invalid/",
                          allowed_domains=["fixture.invalid"], configuration={})
        session.add(website)
        session.flush()
        return website.id


@pytest.mark.parametrize("modification", [
    {"verified_count": 12}, {"unit": "claims"}, {"version": True}, {"missing": None},
])
def test_restored_mapping_reconciles_modern_receipt_with_retained_output(client, site, modification):
    item = active(client, site)
    source = item["source_job_id"]
    with transaction() as session:
        job, task = session.get(Job, source), session.get(AgentTask, source)
        receipt = receipt_for(task, job, task.result, publishable=True)
        assert receipt["outcome"] == "verified_complete" and receipt["verified_count"] == 2
        job.execution_state = {"objective_outcome": receipt}
    observation, groups = page()
    identifier = current(site)
    proposal = runtime.propose(identifier, "active", GOAL, {}, observation, groups)
    assert proposal
    with transaction() as session:
        restored = session.get(Job, source)
        restored.execution_state = {"objective_outcome": {**receipt, **modification}}
        # JSON distinguishes true and 1. Python's dict equality does not.
        flag_modified(restored, "execution_state")
    with transaction() as session:
        actual = session.get(Job, source).execution_state["objective_outcome"]
        assert all(type(actual[key]) is type(value) and actual[key] == value for key, value in modification.items())
    with transaction() as session, pytest.raises(ValueError):
        proposal.recheck(session, session.get(Job, identifier), GOAL, {}, observation, groups, proposal.decision)
    assert runtime.propose(current(site), "active", GOAL, {}, observation, groups) is None


def test_reimport_refuses_inconsistent_worker_count(site):
    source = training(site)
    with transaction() as session:
        job, task = session.get(Job, source), session.get(AgentTask, source)
        receipt = receipt_for(task, job, task.result, publishable=True)
        job.execution_state = {"objective_outcome": {**receipt, "verified_count": 50}}
        episode = integration.task_outcome(session, job, task.objective, task.result, legacy_expiry=time.time() + 90)
        assert episode is None


def test_restored_mapper_requires_new_version_review_and_permission(client, site):
    item = active(client, site)
    identifier = current(site)
    observation, groups = page()
    proposal = runtime.propose(identifier, "active", GOAL, {}, observation, groups)
    assert proposal
    with transaction() as session:
        assert restore.replay(session, []) == 0
    with transaction() as session, pytest.raises(ValueError):
        proposal.recheck(session, session.get(Job, identifier), GOAL, {}, observation, groups, proposal.decision)
    assert review(client, item).status_code == 409
    candidate, = client.get(API).json()["items"]
    assert candidate["state"] == "candidate" and candidate["revision"] > item["revision"]
    assert review(client, candidate, acknowledge=False).status_code == 409
    assert runtime.propose(current(site), "active", GOAL, {}, observation, groups) is None
    assert review(client, candidate).status_code == 200
    assert runtime.propose(current(site), "active", GOAL, {}, observation, groups)


def test_historical_lookup_after_consolidation_only_attributes_contemporaneous_sources():
    with transaction() as session:
        first = time.time() - 3600
        content = "Ferry departures are scheduled hourly."
        spec = dict(subject="ferry", predicate="schedule", object="hourly")
        a = add(session, content, reference="first bulletin", valid_from=first, **spec)
        b = add(session, content, reference="second bulletin", valid_from=first + 600, **spec)
        before = time.time()
        assert service.consolidate(session, SCOPE)["groups_merged"] == 1
        present, = service.graph(session, SCOPE, "ferry")["facts"]
        assert {p["reference"] for p in present["provenance"]} == {"first bulletin", "second bulletin"}
        for known in (before, None, time.time()):
            query = Search(query="ferry", at=first + 60, known_at=known)
            historical, = service.retrieve(session, SCOPE, query)["items"]
            fact, = service.graph(session, SCOPE, "ferry", at=query.at, known_at=known)["facts"]
            assert fact["provenance"] == historical["provenance"] == a.provenance
        assert b.provenance != a.provenance


def test_rejected_correction_keeps_original_in_outer_transaction():
    with transaction() as session:
        row = add(session, "Ferry tickets are available online.")
        service.policy(session, OWNER, lock=True).enabled = False
        with pytest.raises(HTTPException) as caught:
            service.correct(session, SCOPE, row.id, Correction(
                revision=1, content="Ferry tickets are available at the office.", reason="Updated timetable"))
        assert caught.value.status_code == 409
        assert row.state == "active" and row.revision == 1 and row.valid_until is None


@pytest.mark.parametrize(("label", "query"), [("Straße", "strasse"), ("ﬂuent", "fluent")])
def test_normalized_lexical_lane_preserves_original_display(label, query):
    with transaction() as session:
        entry = add(session, f"The directory lists {label} here.")
        result, = service.retrieve(session, SCOPE, Search(query=query))["items"]
        assert result["id"] == entry.id and result["content"] == f"The directory lists {label} here."


def test_legacy_memory_also_requires_explicit_opt_in_after_restore(site, monkeypatch):
    monkeypatch.setattr(settings(), "memory_enabled", False)
    identifier = current(site, options={"memory_enabled": "false"})
    with transaction() as session:
        job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
        job.status = "completed"
        task.result = {"claims": [{"text": "The stockroom opens at nine."}]}
        save_memory(session, job, task)
        session.flush()
        assert session.scalar(select(AgentMemory)) is None


def resumed_worker(site, monkeypatch, *, unified, consent, operator):
    monkeypatch.setattr(settings(), "memory_enabled", unified)
    monkeypatch.setattr(settings(), "agent_memory_enabled", operator)
    monkeypatch.setattr(settings(), "memory_context_tokens", 2000)
    monkeypatch.setattr(runner, "ModelClient", SimpleNamespace)
    identifier = current(site, options={"memory_enabled": consent, "max_steps": 8, "max_tokens": 4096})
    content = "List pumps with Function and Tag for the service log."
    with transaction() as session:
        job = session.get(Job, identifier)
        job.started_at = time.time()
        job.snapshot = {"base_url": "https://fixture.invalid/", "allowed_domains": ["fixture.invalid"],
                        "configuration": {"max_duration_seconds": 90}}
        if unified:
            add(session, content, namespace=site)
        else:
            session.add(AgentMemory(owner=OWNER, website_id=site, objective=GOAL,
                                    content={"claims": [{"text": content}]}, expires_at=time.time() + 90))
    return runner.AgentRunner(identifier, "active")


@pytest.mark.parametrize("unified", [False, True], ids=["legacy", "unified"])
@pytest.mark.parametrize(("consent", "operator", "expected"), [
    (True, True, True), (False, True, False), ("false", True, False), (1, True, False), (True, False, False),
])
def test_worker_initial_hints_require_current_boolean_consent(site, monkeypatch, unified, consent, operator, expected):
    worker = resumed_worker(site, monkeypatch, unified=unified, consent=consent, operator=operator)
    assert bool(worker.hints) is expected
    assert worker.options["memory_enabled"] is expected


@pytest.mark.parametrize("change", ["opt_out", "cancel", "lease_transfer"])
def test_legacy_hint_refresh_rechecks_current_job(site, monkeypatch, change):
    worker = resumed_worker(site, monkeypatch, unified=False, consent=True, operator=True)
    assert worker._legacy_hints()
    with transaction() as session:
        if change == "opt_out":
            session.get(AgentTask, worker.id).options = {"memory_enabled": False}
        elif change == "cancel":
            session.get(Job, worker.id).cancel_requested = True
        else:
            session.get(Job, worker.id).lease_token = "replacement"
    assert worker._legacy_hints() == []


async def test_agent_recall_stops_on_expired_lease(site, monkeypatch):
    worker = resumed_worker(site, monkeypatch, unified=True, consent=True, operator=True)
    assert (await embeddings.recall(OWNER, site, GOAL, worker.id))["items"]
    with transaction() as session:
        session.get(Job, worker.id).lease_until = time.time() - 1
    assert not (await embeddings.recall(OWNER, site, GOAL, worker.id))["items"]
