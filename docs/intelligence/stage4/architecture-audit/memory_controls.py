"""Exercise the real worker with the existing publication fixtures, without I/O to a site."""

import asyncio
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from pytest import MonkeyPatch
from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_tree import revision  # noqa: E402
import conftest  # noqa: E402
from test_agent import new_task  # noqa: E402
from app.agent.claim_review import completion_digest  # noqa: E402
from app.agent.contracts import Decision, Verification  # noqa: E402
from app.agent.runner import AgentRunner  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import AgentMemory, AgentTask, AutomationEvent, Job, transaction  # noqa: E402
from app.jobs import claim  # noqa: E402
from app import worker  # noqa: E402


def enqueue(client, patch, objective="Verify the price of the amber lamp.", **options):
    # Match test_publication_authority.start. Use the same adapter for main,
    # where that test module did not yet exist. No provider is contacted.
    target = conftest.target.__wrapped__(client)
    patch.setattr(settings(), "ai_provider", "local")
    patch.setattr(settings(), "browser_session_persistence", False)
    patch.setattr(settings(), "agent_memory_enabled", True)
    task = new_task(client, target, objective, mode="autonomous", **options)
    pair = claim()
    assert pair[0] == task["id"]
    return pair


def snapshot(job_id):
    with transaction() as session:
        job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
        emissions = list(session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == job_id)))
        return job.status, bool(task.result), emissions, job.execution_state


async def complete(runner):
    quote = "The amber lamp costs €36."
    url = runner.snapshot["base_url"]
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=url), tabs={}, active="main")
    runner.memory["execution_route"] = {"name": "general"}
    runner.memory["evidence"] = [{"id": "proof", "url": url, "step_id": 1, "quote": quote}]

    async def verify(kind, payload, schema, **kwargs):
        assert kind == "verify"
        return Verification(complete=True, explanation="Checked the observed source", checks=[
            {"criterion": item, "met": True, "evidence_ids": ["proof"]} for item in payload["success_criteria"]
        ])

    runner.ask_model = verify
    await runner.prepare_plan({"url": url, "title": "Receipt", "headings": []}, deterministic=True)
    decision = Decision(decision="COMPLETE", observation=quote, expected_result="Verified value",
                        reason="Confirm the observation", confidence=1,
                        claims=[{"text": quote, "evidence_ids": ["proof"]}])
    result = await runner.complete(decision)
    runner.memory["completion_digest"] = completion_digest(result)
    await runner.checkpoint(runner.controller)
    runner.verified_result = result


async def trial(enabled, event):
    with (MonkeyPatch.context() as patch, contextmanager(conftest.database.__wrapped__)(),
          contextmanager(conftest.client.__wrapped__)() as client):
        job_id, token = enqueue(client, patch, memory_enabled=enabled)
        trace = {"requested_memory": enabled, "event": event}
        if event == "policy_disabled":
            patch.setattr(settings(), "agent_memory_enabled", False)
        if event == "pause_resume":
            assert client.post(f"/api/jobs/{job_id}/pause").status_code == 200

        async def simulated(runner):
            trace["runner_memory"] = runner.options["memory_enabled"]
            trace["prior_hints"] = len(runner.hints)
            await complete(runner)
            trace["verified_before_handoff"] = runner.verified_result["verification"]["complete"]

        patch.setattr(AgentRunner, "run", simulated)
        if event == "pause_resume":
            running = asyncio.create_task(worker.execute(job_id, token))
            async with asyncio.timeout(5):
                while not running.done():
                    with transaction() as session:
                        if session.get(Job, job_id).status == "paused":
                            break
                    await asyncio.sleep(0.02)
            if "runner_memory" in trace:
                trace["ran_before_resume"] = True
            if not running.done():
                response = client.post(f"/api/jobs/{job_id}/resume")
                if response.status_code != 200:
                    assert response.status_code == 409 and trace.get("ran_before_resume")
            await running
        else:
            await worker.execute(job_id, token)
        status, published, events, state = snapshot(job_id)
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
        "revision": revision,
        "runner": "test_publication_authority.complete",
        "results": [asyncio.run(trial(flag, case)) for flag in (False, True)
                    for case in ("ordinary", "policy_disabled", "pause_resume")],
    }, indent=2))
