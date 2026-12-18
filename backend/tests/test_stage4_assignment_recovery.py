"""Revalidate route identity and all capacity before starting a worker."""

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app import coordination, jobs, worker
from app.db import Job, Lease, NetworkAssignment, transaction
from test_stage4_lease_coordination import POSTGRES, active, observe_attempt, one_slot, shorten  # noqa: F401


def bind(pair, policy=None):
    router = SimpleNamespace(assignment_tokens={}, policy=policy or (lambda _: SimpleNamespace(mode="direct")))
    runner = SimpleNamespace(id=pair[0], token=pair[1], cfg={"browser": "chromium"})
    return coordination.assign(runner, router)


@pytest.mark.parametrize("operation", ["bind", "update"])
@pytest.mark.parametrize("state", ["expired", "inactive", "other_holder"])
def test_lost_assignment_cannot_be_reactivated_or_rerouted(operation, state):
    pair = active("crawl")
    shorten(pair, 20)
    with transaction() as session:
        row = session.get(NetworkAssignment, pair[0])
        if state == "expired":
            row.expires_at = time.time() - 1
        elif state == "inactive":
            row.active = False
        else:
            row.token = "other-worker"
    with pytest.raises(InterruptedError):
        if operation == "bind":
            bind(pair)
        else:
            coordination.route_changed(pair[0], "different", pair[1])
    with transaction() as session:
        row = session.get(NetworkAssignment, pair[0])
        assert row.endpoint is None
        if state == "other_holder":
            assert row.token == "other-worker"


def test_changed_identity_during_binding_must_be_revalidated():
    pair = active("crawl")
    shorten(pair, 20)

    def changed(_):
        with transaction() as session:
            session.get(NetworkAssignment, pair[0]).endpoint = "replacement"
        return SimpleNamespace(mode="direct")

    with pytest.raises(InterruptedError):
        bind(pair, changed)
    with transaction() as session:
        assert session.get(NetworkAssignment, pair[0]).endpoint == "replacement"


def test_previous_inactive_identity_can_be_rebound_under_new_token():
    first = active("crawl")
    shorten(first, -1)
    with transaction() as session:
        session.get(NetworkAssignment, first[0]).active = False
    jobs.recover_expired()
    second = jobs.claim()
    assert second and second[0] == first[0] and second[1] != first[1]
    assert bind(second) == "Synthetic"
    coordination.route_changed(second[0], None, second[1])
    with transaction() as session:
        row = session.get(NetworkAssignment, first[0])
        assert row.active and row.token == second[1] and row.expires_at > time.time()


def test_route_change_waiting_for_assignment_lock_observes_expiry():
    pair = active("crawl")
    expiry = shorten(pair, 1.)
    table = "network_assignments" if POSTGRES else "automation_jobs"
    with observe_attempt(table) as (pool, arrived, observed):
        with transaction() as lock:
            lock.execute(update(NetworkAssignment).where(NetworkAssignment.job_id == pair[0])
                         .values(active=NetworkAssignment.active))
            changed = pool.submit(coordination.route_changed, pair[0], "changed", pair[1])
            assert arrived.wait(5) and observed[0] < expiry
            threading.Event().wait(max(0, expiry + .08 - time.time()))
            assert not changed.done()
        with pytest.raises(InterruptedError):
            changed.result(timeout=5)
    with transaction() as session:
        assert session.get(NetworkAssignment, pair[0]).endpoint is None


@pytest.mark.parametrize("loss", ["before", "during"])
def test_worker_checks_resources_before_construction_and_before_run(monkeypatch, loss):
    pair = active("crawl")
    events = []
    if loss == "before":
        with transaction() as session:
            session.delete(session.get(Lease, "slot:0"))

    class Stub:
        def __init__(self, *_):
            events.append("init")
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()
            if loss == "during":
                with transaction() as session:
                    session.delete(session.get(Lease, "execution:" + pair[0]))

        async def run(self):
            events.append("run")

    monkeypatch.setattr(worker, "Runner", Stub)
    asyncio.run(worker.execute(*pair))
    assert events == ([] if loss == "before" else ["init"])
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.status != "completed" and job.lease_until <= time.time()


async def test_duplicate_delivery_cannot_launch_or_release_the_active_worker(monkeypatch):
    pair = active("crawl")
    expiry = shorten(pair, 20, assignment=False)
    started, release = asyncio.Event(), asyncio.Event()
    observations = []

    class Stub:
        def __init__(self, *_):
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()
            with transaction() as session:
                observations.append(session.get(Lease, "execution:" + pair[0]).expires_at)

        async def run(self):
            started.set()
            await release.wait()

    monkeypatch.setattr(worker, "Runner", Stub)
    original = asyncio.create_task(worker.execute(*pair))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        await asyncio.wait_for(worker.execute(*pair), timeout=5)
        with transaction() as session:
            assert session.get(Job, pair[0]).status == "running"
            assert session.get(Lease, "execution:" + pair[0]).expires_at > time.time()
    finally:
        release.set()
        await original
    assert observations == [expiry]
    with transaction() as session:
        assert session.get(Job, pair[0]).status == "completed"
