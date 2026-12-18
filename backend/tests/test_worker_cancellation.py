"""Cancellation must not abandon the execution lease or re-run a committed handoff."""
import asyncio
import threading

import pytest
from sqlalchemy import select

from app import worker
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor
from app.db import Job, Lease, transaction
from test_publication_authority import complete, snapshot, start  # noqa: F401


def released(job_id, token):
    with transaction() as session:
        assert session.get(Job, job_id).lease_until == 0
        assert not session.scalar(select(Lease.name).where(Lease.token == token, Lease.expires_at > 0).limit(1))


async def cancel_repeatedly(execution):
    for _ in range(4):
        execution.cancel()
        await asyncio.sleep(0)


@pytest.mark.parametrize("stage", ["startup", "paused", "committed"])
async def test_worker_joins_sql_ownership_before_acknowledging_stop(start, monkeypatch, stage):  # noqa: F811
    job_id, token = start(memory_enabled=False)
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()
    original = worker.database_call
    visits, handoffs = [], []

    async def dispatch(runner):
        visits.append(runner.id)
        await complete(runner)
        if stage == "paused":
            with transaction() as session:
                session.get(Job, job_id).pause_requested = True

    async def observe(function, *args, **kwargs):
        def delayed():
            result = function(*args, **kwargs)
            if function.__name__ == "finalize":
                handoffs.append(bool(result))
            if (stage == "startup" and function.__name__ == "initialize"
                    or stage != "startup" and function.__name__ == "finalize" and len(handoffs) == 1):
                loop.call_soon_threadsafe(entered.set)
                assert release.wait(10)
            return result
        return await original(delayed)

    monkeypatch.setattr(worker, "database_call", observe)
    monkeypatch.setattr(AgentRunner, "run", dispatch)
    async with IOExecutor(2) as pool:
        execution = asyncio.create_task(worker.execute(job_id, token, pool))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            await cancel_repeatedly(execution)
        finally:
            release.set()
        outcome, = await asyncio.wait_for(asyncio.gather(execution, return_exceptions=True), 5)
        pending = len(pool.pending)
    status, published, events, _ = snapshot(job_id)
    assert visits == ([] if stage == "startup" else [job_id])
    assert status == ("completed" if stage == "committed" else "cancelled")
    assert handoffs == ([True, False] if stage == "paused" else [False])
    assert published == (stage == "committed")
    assert events.count("goal_verified") == int(published)
    released(job_id, token)
    assert outcome is None and not pending


async def test_repeated_stop_during_dispatch_shutdown_still_finalizes(start, monkeypatch):  # noqa: F811
    job_id, token = start(memory_enabled=False)
    started, stopping = asyncio.Event(), asyncio.Event()
    release, stopped = asyncio.Event(), asyncio.Event()

    async def dispatch(runner):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopping.set()
            await release.wait()
            stopped.set()

    monkeypatch.setattr(AgentRunner, "run", dispatch)
    async with IOExecutor(2) as pool:
        execution = asyncio.create_task(worker.execute(job_id, token, pool))
        try:
            await asyncio.wait_for(started.wait(), 5)
            execution.cancel()
            await asyncio.wait_for(stopping.wait(), 5)
            await cancel_repeatedly(execution)
        finally:
            release.set()
        outcome, = await asyncio.wait_for(asyncio.gather(execution, return_exceptions=True), 5)
        pending = len(pool.pending)
    assert snapshot(job_id)[:2] == ("cancelled", False)
    released(job_id, token)
    assert stopped.is_set() and outcome is None and not pending
