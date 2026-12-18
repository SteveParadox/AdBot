"""A negative lease observation can skip work but can never authorize admission."""
from types import SimpleNamespace

import pytest
from sqlalchemy import event, select

from app import jobs
from app.config import settings
from app.db import Job, Lease, Website, engine, transaction

BUSY = "store.reserved.test"
FREE = "independent.test"
NOW = 6000.


@pytest.fixture
def queue(monkeypatch):
    monkeypatch.setattr(jobs, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(settings(), "max_concurrent_agents", 1)
    monkeypatch.setattr(settings(), "max_browser_sessions", 2)
    monkeypatch.setattr(settings(), "max_concurrency", 2)

    def add(*domains, agent=False, n=1, priority=0, created=NOW):
        with transaction() as db:
            site = Website(name="Test", owner="local", base_url="https://site.test/",
                           allowed_domains=list(domains), configuration={})
            db.add(site)
            db.flush()
            rows = [Job(owner=site.owner, website_id=site.id, job_type="agent" if agent else "crawl",
                        priority=priority, created_at=created + index / 1000,
                        snapshot={"allowed_domains": site.allowed_domains}) for index in range(n)]
            db.add_all(rows)
            db.flush()
            return rows[0].id

    return add


@pytest.mark.parametrize("reason", ["domain", "multi", "agents", "agent-slot", "browser"])
def test_occupied_prefix_does_not_repeat_the_same_sql(queue, monkeypatch, reason):
    if reason == "browser":
        monkeypatch.setattr(settings(), "max_browser_sessions", 1)
    if reason == "agent-slot":
        with transaction() as db:
            db.add(Lease(name="agent-slot:0", token="another", expires_at=NOW + 20))
    else:
        holder = queue(BUSY, agent=reason == "agents")
        assert jobs.claim()[0] == holder
    if reason in ("agents", "agent-slot"):
        queue("another.test", n=90, agent=True)
    elif reason == "multi":
        queue("*.reserved.test", FREE, n=90, agent=True)
    else:
        queue(BUSY, n=90)
    # An older, low-priority job still outranks a new one in the free domain.
    queue("new.test", priority=-1)
    winner = queue(FREE, priority=-3, created=NOW - 3 * settings().priority_aging_seconds + 1,
                   agent=reason == "multi")
    statements = []

    def count(*_):
        statements.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        picked = jobs.claim()
    finally:
        event.remove(engine, "before_cursor_execute", count)
    if reason == "browser":
        assert picked is None
    else:
        assert picked[0] == winner
        assert jobs.heartbeat(*picked)
    # Allow policy and actual admission checks. Ninety copies of the blocked
    # case alone would exceed this limit even at one statement apiece.
    assert len(statements) < 65


@pytest.mark.parametrize("resource", ["domain", "agent-slot"])
def test_savepoint_local_collision_does_not_block_a_later_job(queue, monkeypatch, resource):
    first = queue(BUSY, agent=True, priority=1)
    second = queue(BUSY, agent=True)
    actual = jobs.acquire
    collision = False

    def provisional(session, name, token, now):
        nonlocal collision
        if not collision and name.startswith(resource + ":"):
            collision = True
            assert actual(session, name, token, now)
        return actual(session, name, token, now)

    monkeypatch.setattr(jobs, "acquire", provisional)
    selected = jobs.claim()
    assert collision and selected[0] == second
    assert jobs.heartbeat(*selected)
    with transaction() as db:
        assert db.get(Job, first).status == "queued"


@pytest.mark.parametrize("resource", ["domain", "agent", "agent-slot"])
def test_expiring_hold_is_reconsidered_during_the_scan(queue, monkeypatch, resource):
    agent = resource != "domain"
    if resource == "agent-slot":
        with transaction() as db:
            db.add(Lease(name="agent-slot:0", token="another", expires_at=NOW + .01))
    else:
        owner = queue(BUSY, agent=agent)
        _, token = jobs.claim()
        with transaction() as db:
            db.get(Job, owner).lease_until = NOW + .01
            for lease in db.scalars(select(Lease).where(Lease.token == token)):
                lease.expires_at = NOW + .01
    queue(BUSY, agent=agent, priority=2)
    expected = queue(BUSY, agent=agent, priority=1)
    queue(FREE)
    # One clock read for ordering and another for the first candidate. The
    # original holding delivery expires before the next candidate.
    times = iter([NOW, NOW])
    monkeypatch.setattr(jobs, "time", SimpleNamespace(time=lambda: next(times, NOW + .01)))
    picked = jobs.claim()
    assert picked[0] == expected and jobs.heartbeat(*picked)


def test_early_release_is_visible_to_the_next_claim(queue):
    holder = queue(BUSY)
    _, token = jobs.claim()
    pending = queue("*.reserved.test")
    assert jobs.claim() is None
    with transaction() as db:
        job = jobs.owned_job(db, holder, token, write=True)
        job.status = "completed"
        job.lease_until = 0
        jobs.release_lease(db, holder, token)
    assert jobs.claim()[0] == pending


@pytest.mark.parametrize("limit", [1, 256])
def test_two_held_sites_leave_unrelated_slot_and_domain_free(queue, monkeypatch, limit):
    monkeypatch.setattr(jobs, "_MAX_BLOCKED_DOMAINS", limit)
    owner = queue(BUSY, "second.test")
    original = jobs.claim()
    assert original[0] == owner
    for blocked in ("*.reserved.test", "second.test", BUSY, "second.test"):
        queue(FREE, blocked, agent=True, priority=2)
    available = queue(FREE, agent=True)
    selected = jobs.claim()
    assert selected[0] == available
    assert jobs.heartbeat(*original)
    assert jobs.heartbeat(*selected)
    assert jobs.claim() is None


@pytest.mark.parametrize("change", ["renews", "releases"])
def test_rechecking_an_observed_deadline_requires_the_real_lease(queue, monkeypatch, change):
    queue(BUSY)
    jobs.claim()
    domain = "domain:reserved.test"
    if change == "renews":
        with transaction() as db:
            db.get(Lease, domain).expires_at = NOW + .01
    queue(BUSY, priority=2)
    same_site = queue(BUSY, priority=1)
    independent = queue(FREE)
    actual = jobs.acquire
    observations = []

    def changed(session, name, token, now):
        if name == domain:
            observations.append(now)
            if len(observations) == 2:
                # A fresh DB state can contradict the previous observation.
                row = session.get(Lease, domain)
                row.expires_at = NOW + 60 if change == "renews" else NOW - 1
                session.flush()
        return actual(session, name, token, now)

    times = iter([NOW, NOW])
    later = NOW + (.01 if change == "renews" else 1)
    monkeypatch.setattr(jobs, "time", SimpleNamespace(time=lambda: next(times, later)))
    monkeypatch.setattr(jobs, "acquire", changed)
    selected = jobs.claim()
    assert observations == [NOW, later]
    assert selected[0] == (independent if change == "renews" else same_site)
    assert jobs.heartbeat(*selected)
