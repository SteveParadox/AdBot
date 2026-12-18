"""A repeated process-level stop must not interrupt the worker's ordered teardown."""
import asyncio
import threading
from types import SimpleNamespace

import pytest
from redis.asyncio import Redis

from app import automation, worker
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor
from app.config import settings
from test_agent import agent_config, new_task  # noqa: F401
from test_publication_authority import snapshot
from test_worker_cancellation import released


@pytest.mark.parametrize("phase", ["warmup", "child", "config", "routing", "executor", "wakeup"])
async def test_shutdown_joins_each_owned_resource_in_order(phase, monkeypatch):
    started, blocked, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    resources = []
    closed = []
    pool = IOExecutor(1)
    close_pool = pool.close

    async def finish(name):
        if name == phase:
            blocked.set()
            await release.wait()
        closed.append(name)

    async def close():
        await finish("executor")
        await close_pool()

    async def hold(name):
        resources.append(asyncio.current_task())
        if name != "config":
            started.set()
        try:
            await asyncio.Event().wait()
        finally:
            await finish(name)

    async def warmup():
        if phase == "warmup":
            await hold("warmup")
        return True

    class Wakeup:
        async def ping(self):
            return True

        async def blpop(self, *args, **kwargs):
            await asyncio.Event().wait()

        async def aclose(self):
            await finish("wakeup")

    # Exercise the real owner loop with no OS signals, services or browser.
    monkeypatch.setattr(asyncio.get_running_loop(), "add_signal_handler", lambda *_: None)
    monkeypatch.setattr(settings(), "redis_url", "redis://fixture.invalid")
    monkeypatch.setattr(Redis, "from_url", lambda url: Wakeup())
    monkeypatch.setattr(settings(), "resource_monitoring_enabled", False)
    monkeypatch.setattr(worker, "manager", lambda: SimpleNamespace(start=lambda: None, close=lambda: finish("routing")))
    monkeypatch.setattr(pool, "close", close)
    monkeypatch.setattr(worker, "IOExecutor", lambda _workers: pool)
    monkeypatch.setattr(worker, "pressured", lambda _sample, _config: False)
    monkeypatch.setattr(worker, "recover_expired", lambda: None)
    monkeypatch.setattr(worker, "claim", lambda: ("fixture", "assignment"))
    monkeypatch.setattr(worker, "execute", lambda *args, **kwargs: hold("child"))
    monkeypatch.setattr(automation, "pulse", lambda *args: None)
    monkeypatch.setattr(automation, "get_policy", lambda: SimpleNamespace(concurrency=1))
    monkeypatch.setattr(automation, "watch_configuration", lambda: hold("config"))
    monkeypatch.setattr("app.agent.model.warm_local_fallback", warmup)
    task = asyncio.create_task(worker.main())
    try:
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        await asyncio.wait_for(blocked.wait(), 5)
        for _ in range(3):
            task.cancel()
            await asyncio.sleep(0)
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert closed == ["warmup" if phase == "warmup" else "child", "config", "routing", "executor", "wakeup"]
        assert pool.closed and all(item.done() for item in resources)
    finally:
        release.set()
        for item in (task, *resources):
            item.cancel()
        await asyncio.gather(task, *resources, return_exceptions=True)
        await close_pool()

@pytest.mark.parametrize("trigger", ["cancel", "signal"])
async def test_shutdown_owns_claim_committed_before_delivery(client, target, agent_config, monkeypatch, trigger):  # noqa: F811
    job_id = new_task(client, target, mode="autonomous", memory_enabled=False)["id"]
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()
    signals, dispatched, assignments = [], [], []
    pickup = worker.claim

    def delayed():
        assignment = pickup()
        assert assignment and assignment[0] == job_id
        assignments.append(assignment)
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(10)
        return assignment

    async def ready(*args):
        return True

    async def run(runner):
        dispatched.append(runner.id)

    monkeypatch.setattr(loop, "add_signal_handler", lambda _sig, callback: signals.append(callback))
    monkeypatch.setattr(settings(), "redis_url", "")
    monkeypatch.setattr(settings(), "resource_monitoring_enabled", False)
    monkeypatch.setattr(worker, "pressured", lambda *_: False)
    monkeypatch.setattr(worker, "manager", lambda: SimpleNamespace(start=lambda: None, close=ready))
    monkeypatch.setattr(worker, "claim", delayed)
    monkeypatch.setattr(automation, "pulse", lambda *_: None)
    monkeypatch.setattr("app.agent.model.warm_local_fallback", ready)
    monkeypatch.setattr(AgentRunner, "run", run)
    main = asyncio.create_task(worker.main())
    try:
        await asyncio.wait_for(entered.wait(), 5)
        if trigger == "cancel":
            for _ in range(3):
                main.cancel()
                await asyncio.sleep(0)
        else:
            signals[0]()
    finally:
        release.set()
    result, = await asyncio.wait_for(asyncio.gather(main, return_exceptions=True), 5)
    assert len(assignments) == 1
    assert not dispatched
    assert snapshot(job_id)[:2] == ("cancelled", False)
    released(*assignments[0])
    assert isinstance(result, asyncio.CancelledError) if trigger == "cancel" else result is None


@pytest.mark.parametrize("trigger", ["cancel", "signal"])
async def test_stop_reaches_live_child_while_next_pickup_is_blocked(monkeypatch, trigger):
    loop = asyncio.get_running_loop()
    started, stopped, blocked = asyncio.Event(), asyncio.Event(), asyncio.Event()
    signals, attempts, release = [], [], threading.Event()

    def pickup():
        attempts.append(True)
        if len(attempts) == 1:
            return "fixture", "first"
        loop.call_soon_threadsafe(blocked.set)
        assert release.wait(10)

    async def run(*args, **kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def ready():
        return True

    monkeypatch.setattr(loop, "add_signal_handler", lambda _sig, callback: signals.append(callback))
    monkeypatch.setattr(settings(), "redis_url", "")
    monkeypatch.setattr(settings(), "resource_monitoring_enabled", False)
    monkeypatch.setattr(worker, "pressured", lambda *_: False)
    monkeypatch.setattr(worker, "manager", lambda: SimpleNamespace(start=lambda: None, close=ready))
    monkeypatch.setattr(worker, "recover_expired", lambda: None)
    monkeypatch.setattr(worker, "claim", pickup)
    monkeypatch.setattr(worker, "execute", run)
    monkeypatch.setattr(automation, "pulse", lambda *_: None)
    monkeypatch.setattr(automation, "get_policy", lambda: SimpleNamespace(concurrency=2))
    monkeypatch.setattr("app.agent.model.warm_local_fallback", ready)
    main = asyncio.create_task(worker.main())
    try:
        await asyncio.wait_for(started.wait(), 5)
        await asyncio.wait_for(blocked.wait(), 5)
        if trigger == "cancel":
            main.cancel()
        else:
            signals[0]()
        await asyncio.wait_for(stopped.wait(), 1)
        assert not main.done()
    finally:
        release.set()
        result, = await asyncio.wait_for(asyncio.gather(main, return_exceptions=True), 5)
    assert len(attempts) == 2
    assert isinstance(result, asyncio.CancelledError) if trigger == "cancel" else result is None
