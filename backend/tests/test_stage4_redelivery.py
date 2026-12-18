"""Lost auxiliary rows must not permit a duplicate start or override a pause."""

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import coordination, jobs, worker
from app.db import Job, Lease, NetworkAssignment, transaction
from app.main import pause_resume
from test_stage4_lease_coordination import active, enqueue, one_slot, shorten  # noqa: F401


@pytest.mark.parametrize("loss", ["expired", "deleted"])
async def test_duplicate_cannot_replace_a_lost_execution_under_the_same_delivery(monkeypatch, loss):
    pair = active("crawl")
    renewed = threading.Event()
    started, release = asyncio.Event(), asyncio.Event()
    executions = []

    def beat(*args):
        result = jobs.heartbeat(*args)
        if result:
            renewed.set()
        return result

    class Stub:
        def __init__(self, _, token):
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()
            self.original = token == pair[1]

        async def run(self):
            executions.append(self.original)
            if not started.is_set():
                started.set()
                await release.wait()
                raise InterruptedError("Original worker lost its execution reservation")

    monkeypatch.setattr(worker, "Runner", Stub)
    monkeypatch.setattr(worker, "heartbeat", beat)
    original = asyncio.create_task(worker.execute(*pair))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        assert await asyncio.to_thread(renewed.wait, 5)
        with transaction() as session:
            execution = session.get(Lease, "execution:" + pair[0])
            if loss == "deleted":
                session.delete(execution)
            else:
                execution.expires_at = time.time() - 1
        await asyncio.wait_for(worker.execute(*pair), timeout=5)
        assert executions == [True]
        assert not jobs.heartbeat(*pair, require_execution=True)
    finally:
        release.set()
        await original
    jobs.recover_expired()
    second = jobs.claim()
    assert second and second[0] == pair[0] and second[1] != pair[1]
    await worker.execute(*second)
    assert executions == [True, False]
    with transaction() as session:
        assert session.get(Job, pair[0]).status == "completed"


@pytest.mark.parametrize("operation", ["renew", "failover", "rebind"])
def test_missing_previously_bound_assignment_fails_closed(operation):
    pair = active("crawl")
    shorten(pair, 20)
    runner = SimpleNamespace(id=pair[0], token=pair[1], cfg={"browser": "chromium"})
    router = SimpleNamespace(assignment_tokens={}, policy=lambda _: SimpleNamespace(mode="direct"),
                             bind=lambda *_: None)
    assert coordination.assign(runner, router) == "Synthetic"
    with transaction() as session:
        session.delete(session.get(NetworkAssignment, pair[0]))
    if operation == "renew":
        assert not jobs.heartbeat(*pair)
    else:
        with pytest.raises(InterruptedError):
            if operation == "failover":
                coordination.route_changed(pair[0], "new", pair[1])
            else:
                coordination.assign(runner, router)
    with transaction() as session:
        assert session.get(NetworkAssignment, pair[0]) is None


@pytest.mark.parametrize("acknowledged", [True, False])
def test_individual_pause_survives_recovery_until_owner_resumes(acknowledged):
    pair = active("crawl")
    pause_resume(pair[0], "synthetic", True)
    if acknowledged:
        with transaction() as session:
            session.get(Job, pair[0]).status = "paused"
    shorten(pair, -1, assignment=False)
    jobs.recover_expired()
    assert jobs.claim() is None
    with pytest.raises(HTTPException) as denial:
        pause_resume(pair[0], "different", False)
    assert denial.value.status_code == 404
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.pause_requested and job.status == "queued" and job.lease_token is None
    resumed = pause_resume(pair[0], "synthetic", False)
    assert not resumed["pause_requested"] and resumed["status"] == "queued"
    second = jobs.claim()
    assert second and second[0] == pair[0] and second[1] != pair[1]


def test_unpaused_queued_job_rejects_pause_and_resume():
    identifier = enqueue("crawl")
    for pause in (True, False):
        with pytest.raises(HTTPException) as denial:
            pause_resume(identifier, "synthetic", pause)
        assert denial.value.status_code == 409
