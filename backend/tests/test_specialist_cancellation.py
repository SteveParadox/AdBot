"""Real fenced SQL mutations across repeated cancellation from the same worker."""
import asyncio
import threading

import pytest
from sqlalchemy import update

from app.agent import claim_review, coordination
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.db import Job, Lease, transaction
from app.jobs import claim, recover_expired
from test_agent import agent_config  # noqa: F401
from test_durable_review import inputs, parent, runner, state  # noqa: F401


async def cancel_repeatedly(task):
    # Deliver distinct injections, not multiple increments in one loop turn.
    for _ in range(4):
        task.cancel()
        await asyncio.sleep(0)


@pytest.mark.parametrize("slots", [1, 2])
@pytest.mark.parametrize("stage", ["before", "after", "body"])
async def test_interrupt_drains_owned_work_before_retiring_ticket(runner, monkeypatch, slots, stage):  # noqa: F811
    change = coordination._transition
    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    release = threading.Event()
    retired = threading.Event()

    def barrier():
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(10)

    def observed(owner, operation, *args):
        if operation == "start" and stage == "before":
            barrier()
        result = change(owner, operation, *args)
        if operation == "start" and stage == "after":
            barrier()
        if operation == "interrupt":
            retired.set()
        return result

    def blocked(*args):
        barrier()
        args[-1]()  # Cooperative checkpoint must notice the parent stop.
        pytest.fail("The specialist completed after cancellation")

    async with IOExecutor(slots) as pool:
        token = active_io.set(pool)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(coordination, "_transition", observed)
                if stage == "body":
                    patch.setattr(claim_review, "analyze", blocked)
                    patch.setattr(claim_review, "challenge", blocked)
                task = asyncio.create_task(claim_review.review(runner, *inputs(runner)))
                try:
                    await asyncio.wait_for(entered.wait(), 5)
                    await cancel_repeatedly(task)
                    early = await asyncio.to_thread(retired.wait, .05)
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 5)
                assert not pool.pending and not early
        finally:
            active_io.reset(token)
    charged = state(runner)
    assert charged["review_units"] == 2 and charged["review_ledger"]["active"] is None
    assert charged["review_ledger"]["done"] == {}
    assert runner.memory["claim_review"]["vetoes"]
    assert not await claim_review.review(runner, *inputs(runner))
    assert state(runner)["review_units"] == 4


@pytest.mark.parametrize("handoff", [False, True])
async def test_queued_interrupt_is_joined_and_cannot_clear_a_replacement(runner, monkeypatch, handoff):  # noqa: F811
    original = coordination.database_call
    reserved, interrupt, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    attempts = []

    async def delayed(function, *args):
        if function is coordination._transition and args[1] == "interrupt":
            attempts.append(args[0].ticket)
            interrupt.set()
            await release.wait()
        receipt = await original(function, *args)
        if not reserved.is_set():
            # Pause right after the debit, before launching a child.
            assert state(runner)["review_ledger"]["active"]
            runner.gate.clear()
            reserved.set()
        return receipt

    with monkeypatch.context() as patch:
        patch.setattr(coordination, "database_call", delayed)
        task = asyncio.create_task(claim_review.review(runner, *inputs(runner)))
        try:
            await asyncio.wait_for(reserved.wait(), 5)
            task.cancel()
            await asyncio.wait_for(interrupt.wait(), 5)
            if handoff:
                with transaction() as session:
                    session.get(Job, runner.id).lease_until = 0
                    session.execute(update(Lease).where(Lease.token == runner.token).values(expires_at=0))
                recover_expired()
                replacement = AgentRunner(*claim())
                assert replacement.id == runner.id and replacement.token != runner.token
                replacement.memory["evidence"] = runner.memory["evidence"]
                current = parent(replacement)
                assert coordination._transition(current, "start") == (4, 24, {})
            await cancel_repeatedly(task)
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
    assert len(attempts) == 1
    if handoff:
        assert state(replacement)["review_ledger"]["active"][1] == current.ticket
        coordination._transition(current, "interrupt")
        assert state(replacement)["review_units"] == 4
    else:
        assert state(runner)["review_ledger"]["active"] is None
        runner.gate.set()
        assert not await claim_review.review(runner, *inputs(runner))
        assert state(runner)["review_units"] == 4


async def test_stop_before_a_slot_is_available_cannot_incur_a_new_debit(runner, monkeypatch):  # noqa: F811
    original = coordination.database_call
    queued, release = asyncio.Event(), threading.Event()
    entered = threading.Event()

    def occupied():
        entered.set()
        assert release.wait(10)

    async def observe(function, *args):
        queued.set()
        return await original(function, *args)

    async with IOExecutor(1) as pool:
        token = active_io.set(pool)
        blocker = asyncio.create_task(pool.run(occupied))
        try:
            with monkeypatch.context() as patch:
                patch.setattr(coordination, "database_call", observe)
                try:
                    assert await asyncio.to_thread(entered.wait, 5)
                    task = asyncio.create_task(claim_review.review(runner, *inputs(runner)))
                    await asyncio.wait_for(queued.wait(), 5)
                    await cancel_repeatedly(task)
                finally:
                    release.set()
                await blocker
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 5)
                assert not pool.pending
        finally:
            active_io.reset(token)
    assert "review_ledger" not in state(runner) and state(runner).get("review_units", 0) == 0
    assert not await claim_review.review(runner, *inputs(runner))
    assert state(runner)["review_units"] == 2
