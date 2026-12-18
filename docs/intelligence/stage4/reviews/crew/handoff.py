"""Nested worker stops with actual task admission, reviewer and SQLite memory, without a browser or provider."""
import asyncio
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser import LocalPage, start  # noqa: E402

OBJECTIVE = "Verify the price of the Pine Seat."
QUOTES = ("The Pine Seat costs €22.", "The Oak Desk costs €43.", "The Elm Bench costs €15.")


def enqueue(client, port):
    from app.jobs import claim

    site = {"name": "Furniture", "base_url": f"http://127.0.0.1:{port}/", "allowed_domains": ["127.0.0.1"],
            "authorized": True, "configuration": {"max_pages": 2, "max_depth": 1, "max_duration_seconds": 60,
            "delay_seconds": .1, "screenshots": False, "retries": 0, "discover_links": False}}
    web = client.post("/api/websites", json=site).raise_for_status().json()
    task = {"website_id": web["id"], "objective": OBJECTIVE, "mode": "autonomous",
            "max_steps": 8, "max_tokens": 20000, "memory_enabled": True,
            "allow_search_input": False, "allow_form_input": False, "allow_downloads": False}
    submitted = client.post("/api/agent/tasks", json=task).raise_for_status().json()
    owned = claim()
    if not owned or owned[0] != submitted["id"]:
        raise RuntimeError("Could not claim fixture task")
    return owned


async def complete(runner):
    from app.agent.claim_review import completion_digest
    from app.agent.contracts import Decision, Verification

    url = runner.snapshot["base_url"]
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=url), tabs={}, active="main")
    runner.memory["execution_route"] = {"name": "general"}
    runner.memory["evidence"] = [{"id": str(i), "step_id": 1, "url": url, "quote": text}
                                 for i, text in enumerate(QUOTES, 1)]

    async def verify(kind, payload, schema, **kwargs):
        if kind != "verify":
            raise RuntimeError("Unexpected request")
        return Verification(complete=True, explanation="Synthetic vote", checks=[
            {"criterion": name, "met": True, "evidence_ids": ["1"]} for name in payload["success_criteria"]])

    runner.ask_model = verify
    await runner.prepare_plan({"url": url, "title": "Catalogue", "headings": []}, deterministic=True)
    decision = Decision(decision="COMPLETE", observation=QUOTES[0], expected_result="Checked price",
                        reason="Confirm the price", confidence=1, claims=[{"text": QUOTES[0], "evidence_ids": ["1"]}])
    result = await runner.complete(decision)
    runner.memory["completion_digest"] = completion_digest(result)
    await runner.checkpoint(runner.controller)
    runner.verified_result = result


async def exercise(job_id, token, stage):
    from sqlalchemy import select
    from app import worker
    from app.agent import claim_review, coordination, memory
    from app.agent.runner import AgentRunner
    from app.concurrency import IOExecutor
    from app.db import AgentMemory, AgentTask, AutomationEvent, Job, Lease, transaction

    entered, release = Event(), Event()
    database, transition, reviewer = worker.database_call, coordination._transition, claim_review.analyze
    remember = memory.save_memory
    staged, visits = [], []

    def barrier(phase):
        if phase == stage:
            entered.set()
            if not release.wait(12):
                raise TimeoutError("Worker release timeout")

    async def run(runner):
        visits.append(True)
        await complete(runner)

    async def storage(function, *args, **kwargs):
        def call():
            if function.__name__ == "finalize":
                barrier("handoff")
            answer = function(*args, **kwargs)
            if function.__name__ == "initialize":
                barrier("startup")
            if function.__name__ == "finalize":
                barrier("committed")
            return answer
        return await database(call)

    def reservation(parent, operation, *args):
        if operation == "start":
            barrier("admission")
        return transition(parent, operation, *args)

    def analyze(*args):
        barrier("child")
        return reviewer(*args)

    def save(session, job, task):
        remember(session, job, task)
        session.flush()
        staged.append(bool(session.scalar(select(AgentMemory.id).where(AgentMemory.source_job_id == job_id))))
        barrier("memory")

    async with IOExecutor(3) as pool:
        with ExitStack() as guard:
            guard.enter_context(patch.object(AgentRunner, "run", run))
            guard.enter_context(patch.object(worker, "database_call", storage))
            guard.enter_context(patch.object(coordination, "_transition", reservation))
            guard.enter_context(patch.object(claim_review, "analyze", analyze))
            guard.enter_context(patch.object(memory, "save_memory", save))
            task = asyncio.create_task(worker.execute(job_id, token, pool))
            try:
                reached = stage == "control" or await asyncio.to_thread(entered.wait, 5)
                if stage != "control" and reached:
                    for _ in range(4):
                        task.cancel()
                        await asyncio.sleep(0)
            finally:
                release.set()
            outcome, = await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 10)
    with transaction() as session:
        job = session.get(Job, job_id)
        active = session.scalar(select(Lease.name).where(Lease.token == token, Lease.expires_at > 0).limit(1))
        events = list(session.scalars(select(AutomationEvent.event_type).where(AutomationEvent.job_id == job_id)))
        memories = list(session.scalars(select(AgentMemory.id).where(AgentMemory.source_job_id == job_id)))
        return {"stage": stage, "reached": reached, "runs": len(visits), "pending": len(pool.pending),
                "status": job.status, "lease_open": bool(job.lease_until or active),
                "outcome": type(outcome).__name__, "units": job.execution_state.get("review_units", 0),
                "ticket": bool((job.execution_state.get("review_ledger") or {}).get("active")),
                "staged_memory": sum(staged), "final_memory": len(memories), "verified_events": events.count("goal_verified"),
                "completed_events": events.count("completed"), "result": bool(session.get(AgentTask, job_id).result)}


def main(stage):
    from app.config import settings
    from app.main import app
    from fastapi.testclient import TestClient

    cfg = settings()
    cfg.fixture_mode = True
    cfg.ai_provider = "local"
    cfg.ai_model = "synthetic"
    cfg.agent_memory_enabled = True
    cfg.agent_parallel_review = True
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalPage) as server:
        cfg.fixture_port = server.server_port
        cfg.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer " + cfg.api_keys.split(",")[0]})
            row = asyncio.run(exercise(*enqueue(client, server.server_port), stage))
    print(json.dumps(row))


if __name__ == "__main__":
    stages = ("control", "handoff", "memory", "committed", "startup", "admission", "child")
    if len(sys.argv) == 1:
        # One process and SQLite database per case. A stranded lease must
        # remain visible without preventing the next fixture's admission.
        print(json.dumps([json.loads(subprocess.check_output(
            [sys.executable, "-I", str(Path(__file__).resolve()), case])) for case in stages], indent=2))
    elif len(sys.argv) == 2 and sys.argv[1] in stages:
        with tempfile.TemporaryDirectory(prefix="review-handoff-") as directory:
            engine = start(directory)
            try:
                main(sys.argv[1])
            finally:
                engine.dispose()
    else:
        raise ValueError("Unknown cancellation stage")
