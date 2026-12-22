"""Admission uses the complete current assignment. No browser, provider or outgoing request."""
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import jobs
from app.agent import coordination, effects, publication
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import (AgentTask, Job, Lease, NetworkAssignment, ResearchTask, Website, transaction)
from app.research.runner import ResearchRunner
from test_agent import agent_config  # noqa: F401
import test_effect_receipts as forms


live = forms.live


def begin(job_id, token):
    with transaction() as session:
        job = session.get(Job, job_id)
        assert jobs.acquire(session, f"execution:{job_id}", token, time.time(), deadline=job.lease_until)
        job.execution_state = {**job.execution_state, "worker_started": True}


def invalidate(job_id, token, resource):
    with transaction() as session:
        job = session.get(Job, job_id)
        assert job.lease_until > time.time()
        if resource == "site":
            session.get(Website, job.website_id).owner = "different-workspace"
        elif resource == "identity":
            session.add(NetworkAssignment(job_id=job_id, token=token, user_agent="local",
                                          expires_at=time.time() - 1, active=True))
            job.execution_state = {**job.execution_state, "network_identity_bound": True}
        else:
            slot = session.scalars(select(Lease).where(Lease.token == token, Lease.name.startswith(resource + ":"))).first()
            assert slot is not None
            slot.expires_at = time.time() - 1


def launch(live, boundary):
    key, token, _ = live
    begin(key, token)
    runner = AgentRunner(key, token)
    receipt = forms.reserve(live) if boundary == "handoff" else None

    def dispatch():
        if boundary == "handoff":
            return effects.handoff(*live, receipt)
        if boundary == "reserve":
            return forms.reserve(live)
        if boundary == "specialist":
            return coordination.reserve(key, token)
        return runner.account(9, 4, 0, True, {"purpose": "decide"})

    return runner, dispatch


def snapshot(job_id):
    with transaction() as session:
        task = session.get(AgentTask, job_id)
        return (session.get(Job, job_id).execution_state, task.model_calls,
                task.prompt_tokens, task.completion_tokens, task.memory.get("model_requests"))


BOUNDARIES = ("model", "specialist", "reserve", "handoff")


@pytest.mark.parametrize("boundary", BOUNDARIES)
@pytest.mark.parametrize("resource", ("execution", "slot", "agent-slot", "domain", "identity", "site"))
def test_no_new_dispatch_between_heartbeats(live, boundary, resource):
    _, dispatch = launch(live, boundary)
    invalidate(*live[:2], resource)
    before = snapshot(live[0])
    with pytest.raises(InterruptedError):
        dispatch()
    assert snapshot(live[0]) == before


@pytest.mark.parametrize("boundary", BOUNDARIES)
def test_earlier_slot_expires_during_write(live, boundary, monkeypatch):
    runner, dispatch = launch(live, boundary)
    with transaction() as session:
        earliest = time.time() + 2
        session.get(Lease, f"execution:{live[0]}").expires_at = earliest
        assert session.get(Job, live[0]).lease_until > earliest
    before = snapshot(live[0])
    history = list(runner.memory.get("model_requests", []))
    # The final clock read is after the SQL flush. Move only that clock.
    monkeypatch.setattr(publication, "time", SimpleNamespace(time=lambda: earliest))
    with pytest.raises(InterruptedError):
        dispatch()
    assert snapshot(live[0]) == before
    assert runner.memory.get("model_requests", []) == history


@pytest.mark.parametrize("research", (False, True))
def test_slot_loss_blocks_reservation_but_permits_settlement(client, target, monkeypatch, research):
    monkeypatch.setattr(settings(), "ai_provider", "local")
    if research:
        monkeypatch.setattr(settings(), "research_enabled", True)
        response = client.post("/api/research/v1/query", json={"mode": "direct", "question": "What is 6 plus 2?"})
        assert response.status_code == 202
        job_id = response.json()["id"]
    else:
        job_id = forms.fixtures.new_task(client, target)["id"]
    key, token = jobs.claim()
    assert key == job_id
    begin(key, token)
    if research:
        runner = ResearchRunner(key, token)
        runner.record_usage({"model_calls": 1, "tokens_charged": 20})
        invalidate(key, token, "execution")
        with pytest.raises(InterruptedError):
            runner.record_usage({"model_calls": 1, "tokens_charged": 20})
        runner.record_usage({"tokens_charged": -5})
        with transaction() as session:
            usage = session.get(ResearchTask, key).usage
            assert (usage["model_calls"], usage["tokens_charged"]) == (1, 15)
    else:
        runner = AgentRunner(key, token)
        initial = runner.account(10, 10, 0, True, {"purpose": "route"})
        invalidate(key, token, "agent-slot")
        with pytest.raises(InterruptedError):
            runner.account(10, 10, 0, True, {"purpose": "route"})
        runner.account(10, 5, 0, False, initial)
        assert snapshot(key)[1:4] == (1, 10, 5)


def test_shared_model_reservation_does_not_escape_a_rollback(live):
    runner, dispatch = launch(live, "model")
    history = list(runner.memory.get("model_requests", []))
    before = snapshot(live[0])
    with pytest.raises(RuntimeError, match="failed extraction"):
        with transaction() as session:
            runner.account(9, 4, 0, True, {"purpose": "extract"}, session=session)
            raise RuntimeError("failed extraction")
    assert snapshot(live[0]) == before
    assert runner.memory.get("model_requests", []) == history
    dispatch()
    assert runner.memory["model_requests"] == history + [{"purpose": "decide"}]


def test_isolated_verification_debit_survives_worker_restore_and_stale_state(live):
    from app.agent.model import ModelCallBudgetExceeded

    runner, _ = launch(live, "model")
    key, token, _ = live
    reservation = {"purpose": "verify", "isolated_review": True}
    runner.account(9, 4, 0, True, reservation)
    restored = AgentRunner(key, token)
    assert restored.isolated_reviews == 1
    restored.account(9, 4, 0, True, reservation)
    before = snapshot(key)
    assert before[0]["isolated_reviews"] == 2
    assert before[1:4] == (2, 18, 8)
    with pytest.raises(ModelCallBudgetExceeded):
        runner.account(9, 4, 0, True, reservation)
    assert snapshot(key) == before
