"""Exercise a real claim while expired capacity is being reclaimed."""

from concurrent.futures import ThreadPoolExecutor
import threading
import time

import pytest
from sqlalchemy import event, select, update
from sqlalchemy.exc import DBAPIError

from app import jobs
from app.db import Job, Lease, engine, transaction
from test_stage4_lease_coordination import POSTGRES, active, enqueue, one_slot, shorten  # noqa: F401


@pytest.mark.parametrize("staggered", [False, True])
def test_expiry_cleanup_and_next_claim_do_not_deadlock(staggered, record_property):
    old = active()
    new = enqueue()
    expiry = shorten(old, -1, assignment=False)
    if staggered:
        # Still expired, but the later row version can now follow the domain
        # and browser slots during a sequential PostgreSQL update.
        with transaction() as session:
            session.execute(update(Lease).where(Lease.name == "agent-slot:0").values(expires_at=expiry + .1))

    acquired, attempted, proceed = threading.Event(), threading.Event(), threading.Event()
    role = threading.local()

    def after(_conn, cursor, statement, *_args):
        if (getattr(role, "name", "") == "claim" and not acquired.is_set()
                and "update leases" in statement.lower() and cursor.rowcount == 1):
            acquired.set()
            assert proceed.wait(10)

    def before(_conn, _cursor, statement, *_args):
        # SQLite waits at its first write. PostgreSQL can already have locked
        # the old job and proceeds independently up to the resource rows.
        barrier = "leases" if POSTGRES else "update automation_jobs"
        if getattr(role, "name", "") == "recover" and barrier in statement.lower():
            attempted.set()

    def run(name, operation):
        role.name = name
        try:
            result = operation()
        except DBAPIError as exc:
            return getattr(exc.orig, "sqlstate", None) or "database_error"
        if name == "claim" and (not result or result[0] != new):
            return "no_claim"
        return "ok"

    event.listen(engine, "after_cursor_execute", after)
    event.listen(engine, "before_cursor_execute", before)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            claimant = pool.submit(run, "claim", jobs.claim)
            try:
                assert acquired.wait(5)
                recovery = pool.submit(run, "recover", jobs.recover_expired)
                assert attempted.wait(5)
                threading.Event().wait(.25)
                assert not recovery.done()
            finally:
                proceed.set()
            results = claimant.result(timeout=8), recovery.result(timeout=8)
    finally:
        event.remove(engine, "after_cursor_execute", after)
        event.remove(engine, "before_cursor_execute", before)
    record_property("claim", results[0])
    record_property("recovery", results[1])
    assert results == ("ok", "ok")
    with transaction() as session:
        assert session.get(Job, old[0]).status == "queued"
        winner = session.get(Job, new)
        assert winner.status == "running" and winner.lease_until > time.time()
        live = session.scalars(select(Lease).where(Lease.expires_at > time.time())).all()
        assert len(live) == 3 and {row.token for row in live} == {winner.lease_token}
