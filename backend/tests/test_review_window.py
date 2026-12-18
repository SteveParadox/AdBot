"""Approval must still refer to a currently leased request at commit."""
import time

import pytest

from app.agent.runner import AgentRunner
from app.db import AgentStep, AgentTask, AutomationControl, Job, Lease, Website, transaction
from conftest import OTHER_AUTH
from test_effect_receipts import REQUEST, setup_step
from test_publication_authority import start  # noqa: F401


def pending(enqueue):
    pair = enqueue(REQUEST, allow_form_input=True, memory_enabled=False)
    AgentRunner(*pair)
    step_id = setup_step(pair[0])
    with transaction() as session:
        session.get(AgentStep, step_id).status = "waiting_user"
        session.get(AgentTask, pair[0]).pending_step_id = step_id
        session.get(Job, pair[0]).status = "waiting_user"
    return pair[0], step_id


@pytest.mark.parametrize("condition", [
    "allow", "decline", "paused", "cancelled", "lease", "adaptive", "duration", "disabled", "lost_slot",
    "other_site", "no_envelope", "bad_deadline", "emergency", "changed_step",
])
def test_operator_must_answer_a_current_request(client, start, condition):  # noqa: F811
    from sqlalchemy import select
    key, step = pending(start)
    with transaction() as session:
        job = session.get(Job, key)
        task = session.get(AgentTask, key)
        if condition == "paused":
            job.status, job.pause_requested = "paused", True
        elif condition == "cancelled":
            job.cancel_requested = True
        elif condition == "lease":
            job.lease_until = time.time() - 1
        elif condition == "lost_slot":
            job.execution_state = {**job.execution_state, "worker_started": True}
            session.scalar(select(Lease).where(Lease.token == job.lease_token)).expires_at = time.time() - 1
        elif condition == "duration":
            job.started_at = time.time() - job.snapshot["configuration"]["max_duration_seconds"] - 1
        elif condition in {"adaptive", "bad_deadline"}:
            deadline = "tomorrow" if condition == "bad_deadline" else time.time() - 1
            task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": deadline}}
        elif condition == "no_envelope":
            task.memory = {**task.memory, "adaptive_budget": None}
        elif condition == "other_site":
            session.get(Website, job.website_id).owner = "new-workspace"
        elif condition == "disabled":
            session.merge(AutomationControl(id=1, policy={"disabled": ["agent"]}))
        elif condition == "emergency":
            session.merge(AutomationControl(id=1, policy={"emergency_stop": True}))
        elif condition == "changed_step":
            task.pending_step_id = None
    endpoint = f"/api/agent/tasks/{key}/review"
    grant = condition != "decline"
    reply = {"approved": grant, "step_id": step}
    allowed = condition in {"allow", "decline", "paused"}
    assert client.post(endpoint, headers=OTHER_AUTH, json=reply).status_code == 404
    assert client.post(endpoint, json=reply).status_code == (200 if allowed else 409)
    assert client.post(endpoint, json=reply).status_code == 409
    with transaction() as session:
        assert session.get(AgentStep, step).approved is (grant if allowed else None)


def test_expiry_during_review_storage_rolls_back_the_response(client, start, monkeypatch):  # noqa: F811
    from app.agent import api

    key, step = pending(start)
    real = api.emit
    calls = []

    def expire(session, *args, **kwargs):
        calls.append(True)
        real(session, *args, **kwargs)
        now = time.time()
        patch.setattr(time, "time", lambda: now + 10000)

    with monkeypatch.context() as patch:
        patch.setattr(api, "emit", expire)
        reply = client.post(f"/api/agent/tasks/{key}/review", json={"approved": True, "step_id": step})
    assert calls and reply.status_code == 409
    with transaction() as session:
        assert session.get(AgentStep, step).approved is None
