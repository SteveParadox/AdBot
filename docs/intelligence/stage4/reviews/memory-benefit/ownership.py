"""Independent restored-job fault with no memory items in the prompt."""
import asyncio
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import application, post, task, transport, website  # noqa: E402


class Reply(BaseModel):
    status: str


async def replay(worker):
    assert worker in {"agent", "research"}
    with application() as (client, origin, _):
        from app.agent.runner import AgentRunner
        from app.config import settings
        from app.db import Job, transaction
        from app.jobs import claim
        from app.research.runner import ResearchRunner
        from app.research.service import Research

        objective = "What is the address of Heron Depot?"
        if worker == "agent":
            identifier = task(client, website(client, origin), objective)
            runner = AgentRunner(*claim())
            assert runner.id == identifier

            async def attempt():
                await runner.ask_model("decide", {"objective": objective, "historical_hints": [],
                                                  "current_page": {}, "session_memory": {}}, Reply)
        else:
            settings().research_enabled = True
            post(client, "/api/research/v1/query", question=objective, mode="direct")
            runner = ResearchRunner(*claim())
            research = Research(runner.owner, runner.question, runner.mode, runner.intent, runner.budget,
                                time.monotonic() + 30, [], runner.publish, runner.gate, charge=runner.charge)

            async def attempt():
                await research.ask("synthesize", "Return a status.", Reply, {"question": objective})

        with transaction() as session:
            session.get(Job, runner.id).owner = "other-workspace"

        emitted = []

        async def receive(request):
            emitted.append(True)
            reply = json.dumps({"status": "ok"})
            return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

        status = "returned"
        with patch("app.agent.model.model_clients", transport(receive)):
            try:
                await attempt()
            except (InterruptedError, asyncio.CancelledError) as error:
                status = type(error).__name__
        return {"worker": worker, "status": status, "model_dispatches_after_owner_change": len(emitted)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(replay(sys.argv[1])), sort_keys=True))
