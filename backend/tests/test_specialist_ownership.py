"""The dispatching worker's slot set must still be intact before heartbeat polls."""
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import worker
from app.agent import coordination, publication
from app.agent.review_protocol import Assertion, Review
from app.agent.runner import AgentRunner
from app.db import AgentTask, Job, Lease, NetworkAssignment, transaction
from test_publication_authority import start  # noqa: F401


@pytest.mark.parametrize("operation,loss", [
    ("start", "execution"), ("start", "agent-slot"), ("start", "domain"),
    ("inline", "execution"), ("reserve", "slot"), ("store", "network"),
    ("finish", "execution"), ("interrupt", "execution"),
])
async def test_partial_lease_loss_between_heartbeats(start, monkeypatch, operation, loss):  # noqa: F811
    job_id, token = start(memory_enabled=False)
    observations = (("proof", "A quoted product field."),)
    review = Review((Assertion(1, observations[0][1], ("proof",)),), observations, (), False)
    rejected = []

    async def lose_capacity(runner):
        parent = coordination.Parent.bind(runner, review, "one reviewed item")
        change = coordination._transition
        if operation in {"store", "finish", "interrupt"}:
            change(parent, "start")
        if operation == "finish":
            for role in parent.roles:
                change(parent, "store", role, [[]])
        with transaction() as session:
            job = session.get(Job, job_id)
            assert job.execution_state["worker_started"]
            before = (job.execution_state.get("review_units"), job.execution_state.get("review_ledger"))
            if loss == "network":
                session.add(NetworkAssignment(job_id=job.id, token=token, user_agent="Synthetic",
                                              expires_at=job.lease_until, active=False))
            else:
                slot = session.scalars(select(Lease).where(
                    Lease.token == token, Lease.name.startswith(loss + ":"))).one()
                slot.token = "replacement"
        try:
            if operation == "reserve":
                coordination.reserve(job_id, token)
            elif operation == "store":
                change(parent, "store", "analyst", [[]])
            else:
                change(parent, operation)
        except InterruptedError:
            rejected.append(True)
        with transaction() as session:
            job = session.get(Job, job_id)
            after = (job.execution_state.get("review_units"), job.execution_state.get("review_ledger"))
            rejected.append(after == before)

    monkeypatch.setattr(AgentRunner, "run", lose_capacity)
    await worker.execute(job_id, token)
    assert rejected == [True, True]
    if loss != "network":
        with transaction() as session:
            assert session.scalar(select(Lease.name).where(Lease.token == "replacement"))


@pytest.mark.parametrize("expired", ["lease", "task"])
@pytest.mark.parametrize("operation", ["reserve", "start"])
def test_expiry_while_writing_cannot_commit_a_new_debit(start, monkeypatch, expired, operation):  # noqa: F811
    runner = AgentRunner(*start(memory_enabled=False))
    with transaction() as session:
        deadline = session.get(Job, runner.id).lease_until
        task = session.get(AgentTask, runner.id)
        task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": deadline - 1}}
    charge = coordination._charge
    clock = SimpleNamespace(time=coordination.time.time)
    monkeypatch.setattr(coordination, "time", clock)
    monkeypatch.setattr(publication, "time", clock)

    def expire(*args):
        debit = charge(*args)
        clock.time = lambda: deadline + (1 if expired == "lease" else -.5)
        return debit

    monkeypatch.setattr(coordination, "_charge", expire)
    with pytest.raises(InterruptedError if expired == "lease" else publication.DeadlineExpired):
        if operation == "reserve":
            coordination.reserve(runner.id, runner.token)
        else:
            observed = (("proof", "A quoted product field."),)
            review = Review((Assertion(1, observed[0][1], ("proof",)),), observed, (), False)
            coordination._transition(coordination.Parent.bind(runner, review, "review"), "start")
    with transaction() as session:
        ledger = session.get(Job, runner.id).execution_state
        assert not {"review_units", "review_ledger"} & ledger.keys()
