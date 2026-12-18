"""Evaluate settlement and selection independently of actual browser or model work."""
import asyncio
import time

import pytest

from check import change, record, start, state
from app.config import settings
from app.db import AgentTask, AutomationControl, Job, transaction
from app.jobs import acquire, claim, owned_job
from test_agent import new_task

try:
    from app.cognition.skills import runtime
    import test_stage4_skill_mapping as mapping
except ImportError:
    mapping = None


def interrupt(runner, change_type):
    if change_type == "replaced":
        with transaction() as db:
            db.get(Job, runner.id).lease_token = "synthetic-replacement"
    elif change_type in {"global_pause", "emergency"}:
        with transaction() as db:
            db.merge(AutomationControl(id=1, policy={
                "paused" if change_type == "global_pause" else "emergency_stop": True,
            }))
    elif change_type == "opt_out":
        with transaction() as db:
            task = db.get(AgentTask, runner.id)
            task.options = {**task.options, "memory_enabled": False}
    else:
        change(runner, change_type)


@pytest.mark.parametrize("kind", ["agent", "research"])
@pytest.mark.parametrize("condition", ["intact", "pause", "cancel", "slot", "job_expiry", "replaced"])
def test_prior_reservation(client, target, monkeypatch, kind, condition):
    runner, reserve = start(client, target, kind, monkeypatch)
    receipt = reserve()
    assert state(runner, kind) == [1, 30]
    interrupt(runner, condition)
    denial = None
    try:
        if kind == "agent":
            runner.account(10, 5, 3, False, receipt)
        else:
            runner.record_usage({"tokens_charged": -15})
    except (InterruptedError, asyncio.CancelledError) as exc:
        denial = type(exc).__name__
    after = state(runner, kind)
    expected = [1, 30] if condition in {"replaced", "job_expiry"} else [1, 15]
    record(boundary=kind + "_settle", condition=condition, expected=expected, after=after, reason=denial,
           passed=after == expected)
    assert after == expected


@pytest.mark.parametrize("boundary", ["mapping_selection", "mapping_review"])
@pytest.mark.parametrize("condition", [
    "intact", "execution", "slot", "job_expiry", "replaced", "cancel", "pause", "global_pause", "emergency",
    "workspace", "retire", "opt_out",
])
def test_mapping(client, target, monkeypatch, boundary, condition):
    if mapping is None:
        record(boundary=boundary, condition=condition, skipped="no_interface")
        pytest.skip("Requires Stage 4 mapping approval")
    from app.agent.runner import AgentRunner
    for field in ("agent_memory_enabled", "memory_enabled"):
        monkeypatch.setattr(settings(), field, True)
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "ai_provider", "local")
    approved = mapping.active(client, target["id"])
    key = new_task(client, target, mapping.GOAL, mode="autonomous", **mapping.OPTIONS)["id"]
    pair = claim()
    assert key == pair[0]
    with transaction() as db:
        job = db.get(Job, key)
        assert acquire(db, "execution:" + key, pair[1], time.time())
        job.execution_state = {**job.execution_state, "worker_started": True}
    runner = AgentRunner(*pair)
    observation, groups = mapping.page()
    observation["url"] = target["base_url"].rstrip("/") + "/list"
    context = (mapping.GOAL, runner.memory, observation, groups)
    if boundary == "mapping_review":
        selected = runtime.propose(*pair, *context)
        assert selected is not None
    if condition == "retire":
        assert mapping.review(client, approved, action="retire").status_code == 200
    else:
        interrupt(runner, condition)
    denied = None
    try:
        if boundary == "mapping_selection":
            admitted = runtime.propose(*pair, *context) is not None
        else:
            with transaction() as db:
                current = owned_job(db, *pair, write=True)
                selected.recheck(db, current, *context, selected.decision)
                admitted = True
    except (InterruptedError, ValueError, asyncio.CancelledError) as exc:
        denied = type(exc).__name__
        admitted = False
    correct = admitted == (condition == "intact")
    record(boundary=boundary, condition=condition, admitted=admitted, reason=denied, passed=correct)
    assert correct
