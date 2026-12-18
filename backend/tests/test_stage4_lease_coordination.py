"""Real database lock waits, lease loss and synthetic worker recovery. No browser."""

import asyncio
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
import threading
import time

import pytest
from sqlalchemy import event, select, update

from app import jobs, worker
from app.agent.coordination import reserve
from app.config import settings
from app.db import (AgentStep, AgentTask, AutomationControl, Job, Lease, NetworkAssignment,
                    Schedule, Website, engine, transaction)


POSTGRES = engine.dialect.name == "postgresql"


@pytest.fixture(autouse=True)
def one_slot(monkeypatch):
    for key in ("max_concurrent_agents", "max_concurrency", "max_browser_sessions"):
        monkeypatch.setattr(settings(), key, 1)
    with transaction() as session:
        session.add(AutomationControl(id=1, policy={"concurrency": 1}))


def enqueue(kind="agent"):
    with transaction() as session:
        domains = ["*.example.invalid", "www.example.invalid"]
        config = {"max_duration_seconds": 90, "max_pages": 5, "retries": 1}
        site = Website(owner="synthetic", name="Store", base_url="https://www.example.invalid/",
                       allowed_domains=domains, configuration=config)
        session.add(site)
        session.flush()
        job = Job(owner=site.owner, website_id=site.id, job_type=kind, status="queued",
                  snapshot={"base_url": site.base_url, "allowed_domains": domains, "configuration": config})
        session.add(job)
        session.flush()
        if kind == "agent":
            session.add(AgentTask(job_id=job.id, objective="Read the equipment specifications.", mode="autonomous",
                                  options={"max_steps": 12}, memory={"adaptive_budget": {
                                      "max_steps": 12, "deadline": time.time() + 120}}))
        return job.id


def active(kind="agent"):
    identifier = enqueue(kind)
    pair = jobs.claim()
    assert pair and pair[0] == identifier
    return pair


def shorten(pair, seconds, *, assignment=True):
    identifier, token = pair
    with transaction() as session:
        expiry = time.time() + seconds
        session.get(Job, identifier).lease_until = expiry
        session.execute(update(Lease).where(Lease.token == token).values(expires_at=expiry))
        if assignment:
            session.add(NetworkAssignment(job_id=identifier, token=token, user_agent="Synthetic", expires_at=expiry))
    return expiry


@contextmanager
def observe_attempt(table):
    """Signal the test when the competing SQL statement reaches the driver."""
    arrived = threading.Event()
    observed = []

    def submitted(_conn, _cursor, statement, *_args):
        if (not observed and threading.current_thread() is not threading.main_thread()
                and table in statement.lower()):
            observed.append(time.time())
            arrived.set()

    event.listen(engine, "before_cursor_execute", submitted)
    try:
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="lease-check") as pool:
            yield pool, arrived, observed
    finally:
        event.remove(engine, "before_cursor_execute", submitted)


@pytest.mark.parametrize("table", ["automation_jobs"] + (["network_assignments", "leases"] if POSTGRES else []))
def test_heartbeat_blocked_past_expiry_cannot_retake_capacity(table, record_property):
    first = active()
    second_id = enqueue()
    expiry = shorten(first, 1.0)
    with observe_attempt(table) as (pool, arrived, observed):
        with transaction() as lock:
            if table == "automation_jobs":
                jobs.owned_job(lock, *first, write=True)
            elif table == "network_assignments":
                lock.get(NetworkAssignment, first[0], with_for_update=True)
            else:
                lock.get(Lease, "agent-slot:0", with_for_update=True)
            renewal = pool.submit(jobs.heartbeat, *first)
            assert arrived.wait(5) and observed[0] < expiry
            record_property("query_before_expiry_ms", round((expiry - observed[0]) * 1000, 2))
            threading.Event().wait(max(0, expiry + .08 - time.time()))
            assert not renewal.done()
            contender = pool.submit(jobs.claim)
            # SQLite has a single writer. PostgreSQL can transfer unrelated
            # rows while the old job or assignment is still locked.
            if POSTGRES and table != "leases":
                wait((contender,), timeout=.7)
            record_property("release_after_expiry_ms", round((time.time() - expiry) * 1000, 2))
        renewed = renewal.result(timeout=5)
        second = contender.result(timeout=5)

    # A second worker may have polled before the renewal transaction ended.
    second = second or jobs.claim()
    try:
        admitted = reserve(*first) is not None
    except InterruptedError:
        admitted = False
    with transaction() as session:
        now = time.time()
        live = list(session.scalars(select(Job.id).where(Job.status == "running", Job.lease_until > now)))
        old_slots = list(session.scalars(select(Lease.name).where(Lease.token == first[1], Lease.expires_at > now)))
        stale_network = session.get(NetworkAssignment, first[0]).expires_at > now
    for name, value in {"renewed": renewed, "live_jobs": len(live), "old_live_slots": len(old_slots),
                        "stale_review_admitted": admitted, "second_claimed": bool(second)}.items():
        record_property(name, value)
    assert not renewed and not admitted and not old_slots and not stale_network
    assert second and second[0] == second_id and live == [second_id]


@pytest.mark.parametrize("fault", ["slot:0", "agent-slot:0", "domain:example.invalid", "missing",
                                   "transferred", "expired_assignment", "inactive_assignment"])
def test_partial_lease_loss_fences_review_and_preserves_foreign_holder(fault):
    pair = active()
    shorten(pair, 20)
    with transaction() as session:
        if fault == "missing":
            session.delete(session.get(Lease, "domain:example.invalid"))
        elif fault == "transferred":
            session.get(Lease, "agent-slot:0").token = "other-worker"
        elif fault == "expired_assignment":
            session.get(NetworkAssignment, pair[0]).expires_at = time.time() - 1
        elif fault == "inactive_assignment":
            session.get(NetworkAssignment, pair[0]).active = False
        else:
            session.get(Lease, fault).expires_at = time.time() - 1
    assert not jobs.heartbeat(*pair)
    with pytest.raises(InterruptedError):
        reserve(*pair)
    if fault == "transferred":
        with transaction() as session:
            row = session.get(Lease, "agent-slot:0")
            assert row.token == "other-worker" and row.expires_at > time.time()


@pytest.mark.parametrize("status", ["running", "paused", "waiting_user"])
def test_live_heartbeat_synchronizes_all_deadlines(status):
    pair = active()
    with transaction() as session:
        session.get(Job, pair[0]).status = status
        assert jobs.acquire(session, "execution:" + pair[0], pair[1], time.time())
    old = shorten(pair, 10)
    assert jobs.heartbeat(*pair)
    with transaction() as session:
        deadline = session.get(Job, pair[0]).lease_until
        assert deadline > old
        leases = list(session.scalars(select(Lease).where(Lease.token == pair[1])))
        assert len(leases) == 4 and {row.expires_at for row in leases} == {deadline}
        assert session.get(NetworkAssignment, pair[0]).expires_at == deadline


@pytest.mark.parametrize("status", ["queued", "completed", "failed", "cancelled"])
def test_inactive_job_cannot_renew_or_authorize_work(status):
    pair = active()
    with transaction() as session:
        session.get(Job, pair[0]).status = status
    assert not jobs.heartbeat(*pair)
    with transaction() as session, pytest.raises(InterruptedError):
        jobs.owned_job(session, *pair, write=True)


@pytest.mark.parametrize("change", ["owner", "expiration"])
def test_owned_job_reloads_a_previously_cached_row_after_lock(change):
    pair = active()
    with transaction() as reader:
        cached = reader.get(Job, pair[0])
        with transaction() as writer:
            job = writer.get(Job, pair[0])
            if change == "owner":
                job.lease_token = "replacement"
            else:
                job.lease_until = time.time() - 1
        assert cached.lease_token == pair[1]
        with pytest.raises(InterruptedError):
            jobs.owned_job(reader, *pair, write=True)


def test_recovery_releases_old_resources_without_releasing_replacement():
    first = active()
    shorten(first, 15)
    with transaction() as session:
        assert jobs.acquire(session, "execution:" + first[0], first[1], time.time())
        session.get(Job, first[0]).lease_until = time.time() - 1
    jobs.recover_expired()
    second = jobs.claim()
    assert second and second[0] == first[0] and second[1] != first[1]
    assert not jobs.heartbeat(*first)
    assert jobs.heartbeat(*second)
    with transaction() as session:
        assert jobs.acquire(session, "execution:" + second[0], second[1], time.time())
        assert not session.get(NetworkAssignment, first[0]).active
        assert session.get(Lease, "agent-slot:0").token == second[1]


def test_expired_inflight_click_stays_uncertain_and_cannot_be_requeued():
    first = active()
    with transaction() as session:
        session.add(AgentStep(job_id=first[0], number=1, status="executing", observation={},
                              decision={"decision": "CLICK"}))
        session.get(Job, first[0]).lease_until = time.time() - 1
    jobs.recover_expired()
    assert jobs.claim() is None and not jobs.heartbeat(*first)
    with transaction() as session:
        job = session.get(Job, first[0])
        assert job.status == "failed" and job.execution_state["uncertain_effect"]
        assert job.execution_state["objective_outcome"]["outcome"] == "external_outcome_unknown"


@pytest.mark.parametrize("operation", ["claim", "tick"])
def test_policy_change_before_queue_write_takes_precedence(operation):
    identifier = enqueue()
    if operation == "tick":
        with transaction() as session:
            job = session.get(Job, identifier)
            session.add(Schedule(website_id=job.website_id, next_run_at=time.time() - 1))
    with observe_attempt("automation_control") as (pool, arrived, _):
        with transaction() as admin:
            admin.get(AutomationControl, 1).policy = {"paused": True}
            admin.flush()
            queued = pool.submit(getattr(jobs, operation))
            assert arrived.wait(5)
            assert not wait((queued,), timeout=.1).done
        assert not queued.result(timeout=5)
    with transaction() as session:
        assert session.get(Job, identifier).status == "queued"
        if operation == "tick":
            assert session.scalar(select(Schedule.enabled))


def test_interrupted_worker_cannot_leave_live_job_without_slots(monkeypatch):
    pair = active("crawl")

    class Interrupted:
        def __init__(self, *_):
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()

        async def run(self):
            raise InterruptedError("worker interruption")

    monkeypatch.setattr(worker, "Runner", Interrupted)
    asyncio.run(worker.execute(*pair))
    with transaction() as session:
        job = session.get(Job, pair[0])
        assert job.lease_until <= time.time()
        assert not session.scalar(select(Lease.name).where(Lease.expires_at > time.time()))
    jobs.recover_expired()
    replacement = jobs.claim()
    assert replacement and replacement[0] == pair[0] and replacement[1] != pair[1]


def test_initialization_wait_across_expiry_cannot_start_a_runner(monkeypatch):
    pair = active("crawl")
    with transaction() as session:
        session.add(Lease(name="execution:" + pair[0], expires_at=0))
    expiry = shorten(pair, 1.0, assignment=False)
    constructions = []

    class Stub:
        def __init__(self, *_):
            constructions.append(True)
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()

        async def run(self):
            raise AssertionError("Unexpected runner dispatch")

    monkeypatch.setattr(worker, "Runner", Stub)

    def dispatch():
        try:
            asyncio.run(worker.execute(*pair))
        except InterruptedError:
            pass

    table = "leases" if POSTGRES else "automation_jobs"
    with observe_attempt(table) as (pool, arrived, observed):
        with transaction() as lock:
            if POSTGRES:
                lock.get(Lease, "execution:" + pair[0], with_for_update=True)
            else:
                jobs.owned_job(lock, *pair, write=True)
            running = pool.submit(dispatch)
            assert arrived.wait(5) and observed[0] < expiry
            threading.Event().wait(max(0, expiry + .08 - time.time()))
        running.result(timeout=5)
    with transaction() as session:
        assert not constructions
        assert session.get(Lease, "execution:" + pair[0]).expires_at <= time.time()
