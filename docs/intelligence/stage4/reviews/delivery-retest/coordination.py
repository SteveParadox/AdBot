"""In-process scheduler with real SQL, bounded barriers and synthetic Redis."""
import asyncio
import threading
import time

import pytest
from redis.asyncio import Redis
from sqlalchemy import select

from app import automation, jobs, worker
from app.config import settings
from app.db import AutomationControl, Job, Lease, Session, Website, transaction
from audit_helpers import isolated, record  # noqa: F401
from test_worker_shutdown import isolate_scheduler


class Wakeup:
    def __init__(self):
        self.reading = asyncio.Event()
        self.first = asyncio.Event()
        self.pending = self.peak = self.calls = self.closes = 0
        self.closed_early = False
        self.deliveries = set()

    async def ping(self):
        return True

    async def blpop(self, name, timeout):
        assert (name, timeout) == ("adbot:wakeup", 1)
        self.calls += 1
        self.pending += 1
        self.peak = max(self.pending, self.peak)
        self.reading.set()
        try:
            if self.calls == 1:
                await self.first.wait()
            else:
                await asyncio.Event().wait()
        finally:
            self.pending -= 1

    async def aclose(self):
        self.closed_early |= bool(self.deliveries or self.pending)
        self.closes += 1


def prepare(target):
    with transaction() as session:
        template = session.get(Website, target["id"])
        ids = {}
        sites = {}
        for name, priority in [("A", 8), ("A2", 7), ("B", 6), ("C", 1)]:
            domain = name[0].lower() + ".invalid"
            if domain not in sites:
                sites[domain] = Website(
                    name=name, owner=template.owner, base_url=f"https://{domain}/", allowed_domains=[domain],
                    configuration=dict(template.configuration),
                )
                session.add(sites[domain])
                session.flush()
            row = jobs.make_job(session, sites[domain], priority=priority)
            ids[row.id] = name
        session.merge(AutomationControl(id=1, policy={"concurrency": 2}))
    return ids


async def within(event):
    try:
        await asyncio.wait_for(event.wait(), 5)
        return True
    except TimeoutError:
        return False


@pytest.mark.parametrize("channel", ["timer", "redis"])
@pytest.mark.parametrize("scenario", ["steady", "shrink", "cancel", "signal"])
async def test_queue(channel, scenario, target, monkeypatch, request):
    keys = prepare(target)
    loop = asyncio.get_running_loop()
    signals = isolate_scheduler(monkeypatch)
    monkeypatch.setattr(settings(), "max_concurrency", 2)
    monkeypatch.setattr(settings(), "max_browser_sessions", 2)

    async def watch():
        await asyncio.Event().wait()

    monkeypatch.setattr(automation, "watch_configuration", watch)
    redis = Wakeup()
    if channel == "redis":
        monkeypatch.setattr(settings(), "redis_url", "redis://synthetic.invalid")
        monkeypatch.setattr(Redis, "from_url", lambda _: redis)
    shutdown = scenario in {"signal", "cancel"}
    acknowledge = threading.Event()
    block = asyncio.Event()
    running = set()
    starts, claims, entries, collisions, retired = [], [], {}, [], []
    entered = {name: asyncio.Event() for name in keys.values()}
    finished = {name: asyncio.Event() for name in keys.values()}
    release = {name: asyncio.Event() for name in keys.values()}
    claim = worker.claim
    dispatch = worker.execute
    high = 0
    over_limit = []
    shrunk = False

    def pickup():
        pair = claim()
        if pair:
            name = keys[pair[0]]
            claims.append(name)
            if shutdown and name == "C":
                loop.call_soon_threadsafe(block.set)
                assert acknowledge.wait(15)
        return pair

    async def run(runner):
        nonlocal high
        name = keys[runner.id]
        starts.append(name)
        entries[name] = time.monotonic()
        if any(old[0] == name[0] for old in running):
            collisions.append(name)
        running.add(name)
        if shrunk and len(running) > 1:
            over_limit.append(name)
        high = max(high, len(running))
        entered[name].set()
        try:
            await release[name].wait()
        finally:
            running.discard(name)

    async def execute(key, token, **kwargs):
        name = keys[key]
        redis.deliveries.add(name)
        if kwargs.get("retire"):
            retired.append(name)
        try:
            return await dispatch(key, token, **kwargs)
        finally:
            redis.deliveries.remove(name)
            finished[name].set()

    monkeypatch.setattr(worker, "claim", pickup)
    monkeypatch.setattr(worker.Runner, "run", run)
    monkeypatch.setattr(worker, "execute", execute)
    task = asyncio.create_task(worker.main())
    progressed = False
    all_finished = False
    baseline = None
    try:
        assert await within(entered["A"]) and await within(entered["B"])
        if channel == "redis":
            assert await within(redis.reading)
        if scenario == "shrink":
            with transaction() as session:
                session.get(AutomationControl, 1).policy = {"concurrency": 1}
            shrunk = True
        release["B"].set()
        assert await within(finished["B"])
        if shutdown:
            # Establish the same unacknowledged claim boundary in both
            # versions, independent of how refill normally occurs.
            redis.first.set()
            assert await within(block)
            if scenario == "cancel":
                task.cancel()
            else:
                signals[0]()
            progressed = await within(finished["A"])
            for _ in range(3):
                task.cancel()
                await asyncio.sleep(0)
            acknowledge.set()
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 8)
            all_finished = finished["A"].is_set() and finished["C"].is_set()
        else:
            if scenario == "shrink":
                # C cannot run until A finishes and the higher priority
                # same-domain sibling A2 gets its turn.
                release["A"].set()
                assert await within(finished["A"])
                release["A2"].set()
            baseline = time.monotonic()
            progressed = await within(entered["C"])
            for item in release.values():
                item.set()
            if progressed:
                all_finished = all(await asyncio.gather(*(within(event) for event in finished.values())))
    finally:
        acknowledge.set()
        task.cancel()
        task_result, = await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 8)
    with Session() as session:
        states = {name: session.get(Job, key).status for key, name in keys.items()}
        now = time.time()
        live = len(list(session.scalars(select(Lease).where(Lease.expires_at > now))))
    latency = round((entries["C"] - baseline) * 1000, 2) if baseline and "C" in entries else None
    termination = type(task_result).__name__
    record(request, claims=claims, starts=starts, retired=retired, states=states, progressed=progressed,
           all_finished=all_finished, peak=high, limit_violations=over_limit, collisions=collisions, live_leases=live,
           wakeup_peak=redis.peak, wakeup_calls=redis.calls, wakeup_closed=redis.closes,
           premature_close=redis.closed_early, pending_reads=redis.pending, refill_ms=latency, termination=termination)
    assert progressed and all_finished and not running and live == 0
    assert not over_limit and not collisions and high == 2 and redis.peak <= 1
    assert redis.pending == 0 and not redis.closed_early and redis.closes == int(channel == "redis")
    assert not redis.deliveries and termination in {"CancelledError", "NoneType"}
    if shutdown:
        assert states == {"A": "cancelled", "B": "completed", "C": "cancelled", "A2": "queued"}
        assert sorted(starts) == ["A", "B"] and claims == ["A", "B", "C"] and retired == ["C"]
    else:
        assert all(state == "completed" for state in states.values())
        assert sorted(starts) == sorted(keys.values()) and retired == []
        assert claims == (["A", "B", "C", "A2"] if not shrunk else ["A", "B", "A2", "C"])
