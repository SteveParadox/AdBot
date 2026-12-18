"""A completed job can free a slot before an idle timer or Redis notification."""
import asyncio
from types import SimpleNamespace

import pytest
from redis.asyncio import Redis

from app import automation, worker
from app.config import settings
from test_worker_shutdown import isolate_scheduler


def scheduler(monkeypatch, pickup, run, wakeup=None):
    async def hold():
        await asyncio.Event().wait()

    isolate_scheduler(monkeypatch)
    monkeypatch.setattr(automation, "get_policy", lambda: SimpleNamespace(concurrency=1))
    monkeypatch.setattr(automation, "watch_configuration", hold)
    monkeypatch.setattr(worker, "recover_expired", lambda: None)
    monkeypatch.setattr(worker, "claim", pickup)
    monkeypatch.setattr(worker, "execute", run)
    if wakeup is not None:
        monkeypatch.setattr(settings(), "redis_url", "redis://fixture.invalid")
        monkeypatch.setattr(Redis, "from_url", lambda url: wakeup)
    return asyncio.create_task(worker.main())


class Wakeup:
    def __init__(self, offline=False):
        self.calls = 0
        self.blocked = asyncio.Event()
        self.release = asyncio.Event()
        self.offline = offline
        self.events = []

    async def ping(self):
        return True

    async def blpop(self, name, timeout):
        assert (name, timeout) == ("adbot:wakeup", 1)
        self.calls += 1
        self.blocked.set()
        try:
            if self.offline:
                raise ConnectionError("lost Redis")
            await self.release.wait()
        finally:
            self.events.append("wake-finished")

    async def aclose(self):
        self.events.append("closed")


@pytest.mark.parametrize("channel", ["timer", "redis", "redis-error"])
async def test_completion_advances_queue_while_idle_wakeup_is_unavailable(monkeypatch, channel):
    """Hold idle waits open. The next claim must follow completion without one."""
    first, second, finish, waiting = (asyncio.Event() for _ in range(4))
    calls = []
    wakeup = None if channel == "timer" else Wakeup(channel == "redis-error")
    sleep = asyncio.sleep

    async def no_idle(delay, *args, **kwargs):
        if delay in (.5, 1):
            waiting.set()
            await asyncio.Event().wait()
        return await sleep(delay, *args, **kwargs)

    def pickup():
        calls.append(len(calls))
        return calls[-1], "assignment"

    async def run(index, _token, io):
        if index == 0:
            first.set()
            await finish.wait()
        else:
            second.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(asyncio, "sleep", no_idle)
    task = scheduler(monkeypatch, pickup, run, wakeup)
    try:
        await asyncio.wait_for(first.wait(), 5)
        if wakeup:
            await asyncio.wait_for(wakeup.blocked.wait(), 5)
            if wakeup.offline:
                await asyncio.wait_for(waiting.wait(), 5)
        assert calls == [0]
        finish.set()
        await asyncio.wait_for(second.wait(), 3)
        assert calls == [0, 1]
        if wakeup:
            assert wakeup.calls == 1
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)
    if wakeup:
        assert wakeup.events == ["wake-finished", "closed"]


async def test_stalled_redis_does_not_starve_sql_queue(monkeypatch):
    wakeup = Wakeup()
    started = asyncio.Event()
    attempts = []

    def pickup():
        attempts.append(True)
        if len(attempts) >= 2:
            return "ready", "assignment"

    async def run(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    task = scheduler(monkeypatch, pickup, run, wakeup)
    try:
        await asyncio.wait_for(wakeup.blocked.wait(), 5)
        await asyncio.wait_for(started.wait(), 4)
        assert len(attempts) == 2 and wakeup.calls == 1
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)
    assert wakeup.events == ["wake-finished", "closed"]


async def test_completion_does_not_skip_backpressure(monkeypatch):
    finished, checked = asyncio.Event(), asyncio.Event()
    attempts = []

    def pickup():
        attempts.append(True)
        return "fixture", "assignment"

    async def run(*args, **kwargs):
        finished.set()

    def pressured(*_):
        if finished.is_set():
            checked.set()
            return True
        return False

    task = scheduler(monkeypatch, pickup, run)
    monkeypatch.setattr(worker, "pressured", pressured)
    try:
        await asyncio.wait_for(checked.wait(), 5)
        assert attempts == [True]
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)


async def test_idle_worker_keeps_poll_backoff(monkeypatch):
    waiting = asyncio.Event()
    attempts = []
    sleep = asyncio.sleep

    def pickup():
        attempts.append(True)

    async def hold(delay, *args, **kwargs):
        if delay == .5:
            waiting.set()
            await asyncio.Event().wait()
        return await sleep(delay, *args, **kwargs)

    monkeypatch.setattr(asyncio, "sleep", hold)
    task = scheduler(monkeypatch, pickup, None)
    try:
        await asyncio.wait_for(waiting.wait(), 5)
        assert attempts == [True]
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)


async def test_completion_refills_against_current_policy(monkeypatch):
    """Shrink concurrency from two to one before the first local completion."""
    first_done, second_running, release, next_slot = (asyncio.Event() for _ in range(4))
    loop = asyncio.get_running_loop()
    reduced = asyncio.Event()
    attempts = []

    def pickup():
        attempts.append(True)
        return len(attempts), "assignment"

    async def run(index, _token, io):
        if index == 1:
            await second_running.wait()
            first_done.set()
        elif index == 2:
            second_running.set()
            await release.wait()
        else:
            next_slot.set()
            await asyncio.Event().wait()

    def policy():
        if first_done.is_set():
            loop.call_soon_threadsafe(reduced.set)
            return SimpleNamespace(concurrency=1)
        return SimpleNamespace(concurrency=2)

    task = scheduler(monkeypatch, pickup, run)
    monkeypatch.setattr(automation, "get_policy", policy)
    try:
        await asyncio.wait_for(reduced.wait(), 5)
        assert len(attempts) == 2
        release.set()
        await asyncio.wait_for(next_slot.wait(), 5)
        assert len(attempts) == 3
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)


@pytest.mark.parametrize("reply", ["timeout", "disconnect"])
async def test_empty_redis_reply_just_after_sql_fallback_does_not_repoll(monkeypatch, reply):
    """Release an idle wait just after the fallback query and before a genuine submission."""
    loop = asyncio.get_running_loop()
    fallback, listening, message, started = (asyncio.Event() for _ in range(4))
    queries, listen_counts = [], []
    wakeup = Wakeup()
    sleep = asyncio.sleep

    async def backoff(delay, *args, **kwargs):
        if reply == "disconnect" and delay == 1 and not fallback.is_set():
            await fallback.wait()
        else:
            await sleep(delay, *args, **kwargs)

    async def read(name, timeout):
        listen_counts.append(len(queries))
        if len(listen_counts) == 1:
            if reply == "disconnect":
                raise ConnectionError
            await fallback.wait()
            return None
        if len(listen_counts) == 2:
            listening.set()
            await message.wait()
            return b"adbot:wakeup", b"job"
        await asyncio.Event().wait()

    def pickup():
        queries.append(True)
        if len(queries) == 2:
            loop.call_soon_threadsafe(fallback.set)
        if message.is_set():
            return "new", "assignment"

    async def execute(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(asyncio, "sleep", backoff)
    monkeypatch.setattr(wakeup, "blpop", read)
    task = scheduler(monkeypatch, pickup, execute, wakeup)
    try:
        await asyncio.wait_for(listening.wait(), 5)
        assert listen_counts == [1, 2]
        message.set()
        await asyncio.wait_for(started.wait(), 5)
    finally:
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)
    assert wakeup.events == ["closed"]
