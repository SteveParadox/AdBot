"""Direct SQLite controls for dispatch after a change to an active job."""
import asyncio
import json
import os
from pathlib import Path
import time

import pytest
from sqlalchemy import select

from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, Job, Lease, ResearchConversation, ResearchTask, Website, engine, transaction
from app.jobs import acquire, claim
from app.research.runner import ResearchRunner
from app.security import PolicyError
from test_agent import new_task

try:
    from app.agent import coordination, effects
    import test_effect_receipts as forms
except ImportError:
    forms = None


COMMON = ["agent", "research"]
OPTIONAL = ["specialist", "reservation", "handoff"]
CHANGES = ["intact", "pause", "cancel", "job_expiry", "execution", "slot", "workspace"]
CASES = [(b, c) for b in COMMON + OPTIONAL for c in CHANGES] + [("handoff", "withdrawal")]


def start(client, target, boundary, monkeypatch):
    assert engine.dialect.name == "sqlite"
    monkeypatch.setattr(settings(), "ai_provider", "local")
    monkeypatch.setattr(settings(), "research_enabled", True)
    if boundary == "research":
        request = client.post("/api/research/v1/query", json={"mode": "direct", "question": "What is 3 plus 5?"})
        assert request.status_code == 202
        identifier = request.json()["id"]
    elif boundary in ("reservation", "handoff"):
        identifier = new_task(client, target, forms.REQUEST, allow_form_input=True)["id"]
    else:
        identifier = new_task(client, target)["id"]
    pair = claim()
    assert pair[0] == identifier
    with transaction() as db:
        job = db.get(Job, identifier)
        assert acquire(db, "execution:" + identifier, pair[1], time.time())
        job.execution_state = {**job.execution_state, "worker_started": True}
    runner = (ResearchRunner if boundary == "research" else AgentRunner)(*pair)
    if boundary in ("reservation", "handoff"):
        live = (*pair, forms.setup_step(identifier))
        with transaction() as db:
            db.get(AgentStep, live[-1]).approved = True
        if boundary == "handoff":
            reserved = forms.reserve(live)
            return runner, lambda: effects.handoff(*live, reserved)
        return runner, lambda: forms.reserve(live)
    if boundary == "specialist":
        return runner, lambda: coordination.reserve(*pair)
    if boundary == "agent":
        return runner, lambda: runner.account(10, 20, 0, True, {"purpose": "route"})
    return runner, lambda: runner.record_usage({"model_calls": 1, "tokens_charged": 30})


def change(runner, condition):
    with transaction() as db:
        job = db.get(Job, runner.id)
        assert job.lease_until > time.time() and job.status == "running"
        if condition == "pause":
            job.pause_requested = True
        elif condition == "cancel":
            job.cancel_requested = True
        elif condition == "job_expiry":
            job.lease_until = time.time() - 1
        elif condition in ("execution", "slot"):
            lease = db.scalars(select(Lease).where(
                Lease.token == runner.token, Lease.name.startswith(condition + ":"),
            )).one()
            lease.expires_at = time.time() - 1
        elif condition == "workspace" and job.job_type == "research":
            db.get(ResearchConversation, runner.conversation).owner = "synthetic-alternate-owner"
        elif condition == "workspace":
            db.get(Website, job.website_id).owner = "synthetic-alternate-owner"
        elif condition == "withdrawal":
            db.scalars(select(AgentStep).where(AgentStep.job_id == job.id)).one().approved = False
        else:
            assert condition == "intact"


def state(runner, boundary):
    with transaction() as db:
        job = db.get(Job, runner.id)
        if boundary == "agent":
            task = db.get(AgentTask, job.id)
            return [task.model_calls, task.prompt_tokens + task.completion_tokens]
        if boundary == "research":
            usage = db.get(ResearchTask, job.id).usage
            return [usage.get("model_calls", 0), usage.get("tokens_charged", 0)]
        if boundary == "specialist":
            return [job.execution_state.get("review_units", 0)]
        return [v["status"] for v in job.execution_state.get("effect_ledger", {}).values()]


def record(**summary):
    with Path(os.environ["AUTHORITY_RESULTS"]).open("a") as file:
        print(json.dumps(summary, separators=(",", ":")), file=file)


@pytest.mark.parametrize("boundary,condition", CASES)
def test_boundary(client, target, monkeypatch, boundary, condition):
    if boundary in OPTIONAL and not forms:
        record(boundary=boundary, condition=condition, skipped="no_interface")
        pytest.skip("Requires the Stage 4 dispatch boundary")
    runner, operation = start(client, target, boundary, monkeypatch)
    change(runner, condition)
    before = state(runner, boundary)
    begin = time.monotonic()
    reason = None
    try:
        result = operation()
        admitted = result is not None or boundary == "research"
    except (InterruptedError, PermissionError, PolicyError, asyncio.CancelledError) as exc:
        admitted = False
        reason = type(exc).__name__
    except (ValueError, RuntimeError) as exc:
        if type(exc).__name__ not in {"AdmissionPaused", "ValueError", "AdmissionScopeChanged"}:
            raise
        admitted = False
        reason = type(exc).__name__
    duration = round((time.monotonic() - begin) * 1000, 3)
    after = state(runner, boundary)
    expected = condition == "intact"
    correct = (admitted == expected) and (before != after) == expected
    record(boundary=boundary, condition=condition, before=before, after=after, admitted=admitted,
           expected=expected, reason=reason, passed=correct, admission_ms=duration)
    assert correct
