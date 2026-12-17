"""Isolated agent bridge. Input is one objective, its policy and an optional fault, never a rubric."""
import asyncio
import json
import os
from pathlib import Path
import resource
import secrets
import sys
import time


def run(request):
    api = secrets.token_hex(32)
    os.environ.update(ADBOT_API_KEYS=api, ADBOT_DATABASE_URL="sqlite:///study.db", ADBOT_REDIS_URL="",
                      ADBOT_FIXTURE_MODE="true", ADBOT_FIXTURE_PORT=str(request["port"]), ADBOT_AI_PROVIDER="disabled",
                      ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ", ADBOT_MEMORY_ENABLED="false",
                      ADBOT_BROWSER_SESSION_PERSISTENCE="false", ADBOT_ARTIFACT_DIR=str(Path.cwd() / "tmp"))
    sys.path.insert(0, str(Path.cwd()))
    from fastapi.testclient import TestClient
    from app.db import Base, engine, Session, AgentStep
    from app.jobs import claim
    from app.worker import execute
    from app.main import app
    from app.agent.runner import AgentRunner
    from app.browser import BrowserCrashed
    from sqlalchemy import select

    Base.metadata.create_all(engine)
    counters = {"attempts": 0, "interrupted": False, "model_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    origin = f"http://127.0.0.1:{request['port']}"
    if request["fault"]:
        previous = AgentRunner.checkpoint

        async def interrupt(self, controller):
            await previous(self, controller)
            if not counters["interrupted"] and len(self.memory["evidence"]) >= 2:
                counters["interrupted"] = True
                # Disconnect the actual, test-owned browser. The worker must
                # take its normal read-only crash/reclaim path.
                await controller.context.browser.close()
                raise BrowserCrashed("Interrupted after two durable observations")

        AgentRunner.checkpoint = interrupt
    with TestClient(app) as client:
        client.headers.update({"Authorization": "Bearer " + api})
        registration = client.post("/api/websites", json={
            "name": "Local read-only records", "base_url": origin + "/section/0", "allowed_domains": ["127.0.0.1"],
            "authorized": True, "configuration": {"max_pages": 15, "max_depth": 3, "max_duration_seconds": 150,
                                                 "delay_seconds": 0.1, "screenshots": False, "retries": 1,
                                                 "allowed_patterns": [origin + "/section/*"]},
        })
        registration.raise_for_status()
        start = time.perf_counter()
        created = client.post("/api/agent/tasks", json={
            "website_id": registration.json()["id"], "objective": request["objective"],
            "success_criteria": request["criteria"], "mode": "autonomous", "max_steps": 24, "max_tokens": 4000,
            "visual_reasoning": False, "memory_enabled": False, "session_persistence": False,
            "allow_downloads": False, "allow_form_input": False, "allow_search_input": False,
        })
        counters["http_status"] = created.status_code
        if created.status_code != 201:
            counters.update(status="unavailable", reason=created.json().get("detail"))
        else:
            task_id = created.json()["id"]
            for _ in range(2):
                pair = claim()
                if not pair:
                    break
                assert pair[0] == task_id
                counters["attempts"] += 1
                asyncio.run(execute(*pair))
                saved = client.get("/api/agent/tasks/" + task_id).json()
                if saved["status"] != "queued":
                    break
            for key in ("status", "result", "error_message", "model_calls", "prompt_tokens", "completion_tokens"):
                counters[key] = saved.get(key)
            with Session() as session:
                counters["steps"] = [
                    [s.id, (s.decision or {}).get("decision"), s.status] for s in session.scalars(
                        select(AgentStep).where(AgentStep.job_id == task_id).order_by(AgentStep.number))
                ]
        counters["seconds"] = round(time.perf_counter() - start, 4)
    engine.dispose()
    counters["max_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    counters["child_max_rss_kib"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    serialized = json.dumps(counters)
    if api in serialized:
        raise RuntimeError("Result contains a credential")
    return serialized


if __name__ == "__main__":
    print(run(json.load(sys.stdin)))
