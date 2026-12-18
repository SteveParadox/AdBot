"""Worker startup must observe the first control decision before invoking run."""

import asyncio

import pytest

from app import worker
from app.api_support import output
from app.db import AutomationControl, Job, transaction
from app.main import cancel_job, pause_resume
from test_stage4_lease_coordination import active, one_slot  # noqa: F401


def change_global(**changes):
    with transaction() as session:
        row = session.get(AutomationControl, 1)
        row.policy = {**row.policy, **changes}


@pytest.mark.parametrize("control", ["pause", "pause_during_init", "global_pause", "cancel", "emergency"])
async def test_first_monitor_decision_precedes_dispatch(monkeypatch, control):
    pair = active("crawl")
    identifier = pair[0]
    if control == "pause":
        pause_resume(identifier, "synthetic", True)
    elif control == "global_pause":
        change_global(paused=True)
    elif control == "cancel":
        cancel_job(identifier, "synthetic")
    elif control == "emergency":
        change_global(emergency_stop=True)
    started, release = asyncio.Event(), asyncio.Event()

    class Stub:
        def __init__(self, *_):
            self.cfg = {"max_duration_seconds": 90}
            self.gate = asyncio.Event()
            self.gate.set()  # Match the browser runner's constructor.
            if control == "pause_during_init":
                pause_resume(identifier, "synthetic", True)

        async def run(self):
            started.set()
            await release.wait()

    monkeypatch.setattr(worker, "Runner", Stub)
    task = asyncio.create_task(worker.execute(*pair))
    try:
        if control in {"cancel", "emergency"}:
            await asyncio.wait_for(task, timeout=5)
            with transaction() as session:
                assert session.get(Job, identifier).status == "cancelled"
            assert not started.is_set()
            return
        async with asyncio.timeout(5):
            while True:
                with transaction() as session:
                    if session.get(Job, identifier).status == "paused":
                        break
                await asyncio.sleep(.01)
        assert not started.is_set()
        if control == "global_pause":
            change_global(paused=False)
        else:
            pause_resume(identifier, "synthetic", False)
        await asyncio.wait_for(started.wait(), timeout=5)
    finally:
        release.set()
        await asyncio.wait_for(task, timeout=5)
    with transaction() as session:
        assert session.get(Job, identifier).status == "completed"


def test_worker_reservation_flags_stay_internal():
    identifier, _ = active("crawl")
    with transaction() as session:
        job = session.get(Job, identifier)
        job.execution_state = {"worker_started": True, "network_identity_bound": True, "history": ["page"]}
        assert output(job)["execution_state"] == {"history": ["page"]}
