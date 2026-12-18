"""Additional rollback and incomplete-claim diagnostics on synthetic SQLite data."""
from copy import deepcopy
import time

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app import jobs
from app.config import settings
from app.cognition.skills import runtime
from app.db import Job, Lease, NetworkAssignment, transaction
from app.security import PolicyError
from check import change, record, start, state
from supplementary import interrupt
from test_agent import new_task
import test_stage4_skill_mapping as mapping


def lose(runner, condition):
    if condition in {"workspace", "replaced"}:
        interrupt(runner, condition)
        return
    with transaction() as db:
        job = db.get(Job, runner.id)
        assert job.status == "running" and job.lease_until > time.time()
        if condition == "missing_slot":
            slot = db.scalars(select(Lease).where(
                Lease.token == runner.token, Lease.name.startswith("slot:"),
            )).one()
            db.delete(slot)
        elif condition == "other_execution":
            db.get(Lease, f"execution:{runner.id}").token = "synthetic-peer"
        elif condition == "job_owner":
            job.owner = "synthetic-alternate"
        elif condition == "lost_identity":
            job.execution_state = {**job.execution_state, "network_identity_bound": True}
            db.add(NetworkAssignment(job_id=job.id, token=runner.token, user_agent="Synthetic", active=True,
                                     expires_at=job.lease_until))
        else:
            raise ValueError(condition)
    if condition == "lost_identity":
        with transaction() as db:
            db.delete(db.get(NetworkAssignment, runner.id))


def admitted(operation):
    try:
        operation()
    except (InterruptedError, PermissionError, PolicyError):
        return False
    return True


@pytest.mark.parametrize("kind", ["agent", "research"])
@pytest.mark.parametrize("condition", [
    "intact", "missing_slot", "other_execution", "lost_identity", "workspace", "job_owner", "replaced",
])
def test_same_ledger(client, target, monkeypatch, kind, condition):
    runner, reserve = start(client, target, kind, monkeypatch)
    receipt = reserve()
    assert state(runner, kind) == [1, 30]
    if condition != "intact":
        lose(runner, condition)
    accepted = admitted(reserve)
    charged = state(runner, kind)
    if kind == "agent":
        settled = admitted(lambda: runner.account(10, 5, 2, False, receipt))
    else:
        settled = admitted(lambda: runner.record_usage({"tokens_charged": -15}))
    after = state(runner, kind)
    expected = [2, 60] if condition == "intact" else [1, 30]
    final = [expected[0], expected[1] - (0 if condition == "replaced" else 15)]
    valid = (accepted == (condition == "intact") and settled == (condition != "replaced")
             and charged == expected and after == final)
    record(boundary=kind, condition=condition, accepted=accepted, charged=charged, settled=settled, after=after,
           passed=valid)
    assert valid


class SimulatedAbort(RuntimeError):
    pass


@pytest.mark.parametrize("boundary", ["agent", "research", "reservation", "handoff", "specialist"])
def test_rollback_then_slot_loss(client, target, monkeypatch, boundary):
    runner, operation = start(client, target, boundary, monkeypatch)
    before = state(runner, boundary)

    def history():
        return deepcopy(getattr(runner, "memory", {}).get("model_requests", []))

    def stop(session):
        session.flush()
        raise SimulatedAbort

    original = history()
    event.listen(Session, "before_commit", stop)
    try:
        with pytest.raises(SimulatedAbort):
            operation()
    finally:
        event.remove(Session, "before_commit", stop)
    rolled_back = state(runner, boundary) == before
    local = original == history()
    lose(runner, "missing_slot")
    accepted = admitted(operation)
    remain = state(runner, boundary) == before
    valid = rolled_back and local and not accepted and remain
    record(boundary=boundary, condition="rollback", sql=rolled_back, local=local, accepted=accepted,
           stable=remain, passed=valid)
    assert valid


@pytest.mark.parametrize("stage", ["reserved", "in_flight"])
def test_uncertainty(client, target, monkeypatch, stage):
    runner, handoff = start(client, target, "handoff", monkeypatch)
    if stage == "in_flight":
        assert admitted(handoff)
    assert state(runner, "handoff") == [stage]
    lose(runner, "missing_slot")
    attempted = admitted(handoff) if stage == "reserved" else False
    assert not jobs.heartbeat(runner.id, runner.token, require_execution=True)
    jobs.recover_expired()
    with transaction() as db:
        job = db.get(Job, runner.id)
        status, uncertain = job.status, job.execution_state.get("uncertain_effect")
    retained = state(runner, "handoff") == [stage]
    valid = not attempted and status == "failed" and uncertain is True and retained
    record(boundary="recovery", condition=stage, accepted=attempted, status=status, unknown=uncertain,
           stable=retained, passed=valid)
    assert valid


@pytest.mark.parametrize("condition", ["intact", "missing_slot", "workspace"])
def test_skill_rollback(client, target, monkeypatch, condition):
    from app.agent.runner import AgentRunner
    monkeypatch.setattr(settings(), "memory_enabled", True)
    monkeypatch.setattr(settings(), "agent_memory_enabled", True)
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "ai_provider", "local")
    site = target["id"]
    first = mapping.active(client, site)
    version = client.post(mapping.API + "/from-task", json={"job_id": mapping.training(site)}).json()
    second = mapping.review(client, version).json()

    def fresh():
        new_task(client, target, mapping.GOAL, mode="autonomous", **mapping.OPTIONS)
        pair = jobs.claim()
        with transaction() as db:
            job = db.get(Job, pair[0])
            assert jobs.acquire(db, "execution:" + job.id, pair[1], time.time())
            job.execution_state = {**job.execution_state, "worker_started": True}
        return AgentRunner(*pair)

    original = fresh()
    observation, groups = mapping.page()
    observation["url"] = target["base_url"].rstrip("/") + "/list"
    context = (mapping.GOAL, original.memory, observation, groups)
    proposal = runtime.propose(original.id, original.token, *context)
    assert proposal.version == second["version"] > first["version"]
    previous = client.get(mapping.API).json()["items"][1]
    assert mapping.review(client, previous, action="rollback").status_code == 200
    with transaction() as db, pytest.raises(ValueError):
        proposal.recheck(db, db.get(Job, original.id), *context, proposal.decision)
    change(original, "job_expiry")
    with transaction() as db:
        db.get(Job, original.id).cancel_requested = True
    jobs.recover_expired()
    new = fresh()
    if condition != "intact":
        lose(new, condition)
    try:
        result = runtime.propose(new.id, new.token, mapping.GOAL, new.memory, observation, groups)
    except InterruptedError:
        result = None
    restored = result is not None and result.version == first["version"]
    valid = restored if condition == "intact" else result is None
    record(boundary="restored_skill", condition=condition, refused_stale=True, restored=restored,
           selection=result is not None, passed=valid)
    assert valid
