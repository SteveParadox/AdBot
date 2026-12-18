"""Exercise the real worker with the existing publication fixtures, without I/O to a site."""

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys

from pytest import MonkeyPatch
from sqlalchemy import func, select

# Run from the checkout being evaluated. Use only a disposable SQLite store.
for name in tuple(os.environ):
    if name.startswith("ADBOT_"):
        del os.environ[name]
backend = Path.cwd() / "backend"
sys.path[:0] = [str(backend / "tests"), str(backend)]
import conftest  # noqa: E402
import test_publication_authority as fixture  # noqa: E402
from app.agent.runner import AgentRunner  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import AgentMemory, AgentTask, Job, transaction  # noqa: E402
from app import worker  # noqa: E402


async def trial(enabled, event):
    with (MonkeyPatch.context() as patch, contextmanager(conftest.database.__wrapped__)(),
          contextmanager(conftest.client.__wrapped__)() as client):
        target = conftest.target.__wrapped__(client)
        start = fixture.start.__wrapped__(client, target, patch)
        job_id, token = start(memory_enabled=enabled)
        trace = {"requested_memory": enabled, "event": event}
        if event == "policy_disabled":
            patch.setattr(settings(), "agent_memory_enabled", False)
        if event == "pause_resume":
            assert client.post(f"/api/jobs/{job_id}/pause").status_code == 200

        async def simulated(runner):
            trace["runner_memory"] = runner.options["memory_enabled"]
            trace["prior_hints"] = len(runner.hints)
            await fixture.complete(runner)
            trace["verified_before_handoff"] = runner.verified_result["verification"]["complete"]

        patch.setattr(AgentRunner, "run", simulated)
        if event == "pause_resume":
            running = asyncio.create_task(worker.execute(job_id, token))
            async with asyncio.timeout(5):
                while True:
                    with transaction() as session:
                        if session.get(Job, job_id).status == "paused":
                            break
                    await asyncio.sleep(0.02)
            assert "runner_memory" not in trace
            assert client.post(f"/api/jobs/{job_id}/resume").status_code == 200
            await running
        else:
            await worker.execute(job_id, token)
        status, published, events, state = fixture.snapshot(job_id)
        with transaction() as session:
            task = session.get(AgentTask, job_id)
            trace.update(
                durable_memory=task.options["memory_enabled"],
                model_calls=task.model_calls,
                stored_hints=session.scalar(select(func.count()).select_from(AgentMemory)),
            )
        return {**trace, "status": status, "published": published, "goal_verified": "goal_verified" in events,
                "outcome": state.get("objective_outcome", {}).get("outcome")}


if __name__ == "__main__":
    print(json.dumps({
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "runner": "test_publication_authority.complete",
        "results": [asyncio.run(trial(flag, case)) for flag in (False, True)
                    for case in ("ordinary", "policy_disabled", "pause_resume")],
    }, indent=2))
