"""A repeated process-level stop must not interrupt the worker's ordered teardown."""
import asyncio
from types import SimpleNamespace

import pytest
from redis.asyncio import Redis

from app import automation, worker
from app.concurrency import IOExecutor
from app.config import settings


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
