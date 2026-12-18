"""A claim can need slots held by more than one expired job."""

from concurrent.futures import ThreadPoolExecutor
import threading
import time

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import DBAPIError

from app import jobs
from app.config import settings
from app.db import AutomationControl, Job, Lease, engine, transaction
from test_stage4_lease_coordination import POSTGRES, active, enqueue, observe_attempt, one_slot, shorten  # noqa: F401


@pytest.mark.parametrize("earlier", ["agent", "crawl"])
def test_recovery_releases_each_expired_delivery_independently(earlier, monkeypatch, record_property):
    # The new agent needs the crawl's domain and the old agent's slot.
    for name in ("max_concurrency", "max_browser_sessions"):
        monkeypatch.setattr(settings(), name, 2)
    with transaction() as session:
        session.get(AutomationControl, 1).policy = {"concurrency": 2}
    crawl = active("crawl")
    agent_id = enqueue()
    with transaction() as session:
        agent = session.get(Job, agent_id)
        agent.snapshot = {**agent.snapshot, "allowed_domains": ["other.invalid"]}
    agent = jobs.claim()
    assert agent and agent[0] == agent_id
    new = enqueue()
    for index, pair in enumerate([agent, crawl] if earlier == "agent" else [crawl, agent]):
        shorten(pair, -2 + index, assignment=False)

    acquired, proceed = threading.Event(), threading.Event()

    def hold_claim(_conn, cursor, statement, *_args):
        if not acquired.is_set() and "update leases" in statement.lower() and cursor.rowcount == 1:
            acquired.set()
            assert proceed.wait(10)

    def outcome(future, claimant=False):
        try:
            result = future.result(timeout=8)
        except DBAPIError as exc:
            return getattr(exc.orig, "sqlstate", None) or "database_error"
        return "ok" if not claimant or (result and result[0] == new) else "no_claim"

    with ThreadPoolExecutor(max_workers=1) as pool:
        event.listen(engine, "after_cursor_execute", hold_claim)
        try:
            claim = pool.submit(jobs.claim)
            assert acquired.wait(5)
            with observe_attempt("leases" if POSTGRES else "update automation_jobs") as (other, reached, _):
                recovery = other.submit(jobs.recover_expired)
                try:
                    assert reached.wait(5)
                    threading.Event().wait(.25)
                    assert not recovery.done()
                finally:
                    proceed.set()
                results = outcome(claim, claimant=True), outcome(recovery)
        finally:
            proceed.set()
            event.remove(engine, "after_cursor_execute", hold_claim)
    record_property("claim", results[0])
    record_property("recovery", results[1])
    assert results == ("ok", "ok")
    with transaction() as session:
        for identifier in (agent_id, crawl[0]):
            old = session.get(Job, identifier)
            assert old.status == "queued" and old.lease_token is None and old.retry_count == 1
        winner = session.get(Job, new)
        assert winner.status == "running" and winner.lease_until > time.time()
        live = session.scalars(select(Lease).where(Lease.expires_at > time.time())).all()
        assert len(live) == 3 and {row.token for row in live} == {winner.lease_token}
