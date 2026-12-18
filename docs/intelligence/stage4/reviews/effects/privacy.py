"""Inspect synthetic marker retention for a server-provided signed redirect destination."""
import asyncio
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks

marker = "SyntheticOpaqueMarker"


class Handler(clicks.Handler):
    def do_GET(self):
        if self.path == "/hop":
            self.send_response(302)
            self.send_header("Location", f"/page?{field}={marker}")
            self.end_headers()
        elif self.path.startswith("/page"):
            self.page("Warehouse hours are 8 am to 8 pm.")
        else:
            self.page('<a href="/hop">Warehouse hours</a>')


class Stop(BaseException):
    pass


async def run(port):
    global field
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.api import task_output
    from app.agent.contracts import TaskInput, Decision
    from app.agent.runner import AgentRunner
    from app.api_support import output
    from app.db import AgentStep, AgentTask, AutomationEvent, Base, Job, Website, PageVisit, engine, transaction
    from app.schemas import TargetConfig
    Base.metadata.create_all(engine)
    url = f"http://127.0.0.1:{port}/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for field in ("public", "access_token", "signature", "session", "X-Amz-Signature", "api%5Fkey"):
            cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=60).model_dump()
            token = secrets.token_hex(14)
            with transaction() as s:
                site = Website(name="Trial", owner="user", base_url=url, allowed_domains=["127.0.0.1"], configuration=cfg)
                s.add(site)
                s.flush()
                job = Job(owner="user", website_id=site.id, job_type="agent", status="running", lease_token=token,
                          lease_until=time.time()+60, started_at=time.time(),
                          snapshot={"base_url": url, "configuration": cfg, "allowed_domains": site.allowed_domains})
                s.add(job)
                s.flush()
                job_id = job.id
                goal = "Open warehouse hours, then verify availability."
                opts = TaskInput(website_id=site.id, objective=goal, mode="autonomous", max_steps=6,
                                 max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                 session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                s.add(AgentTask(job_id=job_id, objective=goal, mode="autonomous", options=opts))
            ctx = await browser.new_context(service_workers="block")
            page = await ctx.new_page()
            r = AgentRunner(job_id, token)
            r.screenshot = AsyncMock(return_value=None)
            prompts = []

            async def fake(kind, payload, schema, observation=None, **kwargs):
                if kind == "plan":
                    return schema.model_validate(payload["seed_plan"])
                prompts.append(marker in json.dumps(payload, default=str))
                if len(prompts) > 1 or kind != "decide":
                    raise Stop
                return Decision(decision="NAVIGATE", url=url+"hop", observation="Warehouse hours",
                                expected_result="Check hours", reason="Read posted timetable", confidence=1)

            r.ask_model = fake
            try:
                await r.execute_steps(page, ctx)
            except Stop:
                pass
            except Exception as exc:
                print(type(exc).__name__, file=sys.stderr)
            with transaction() as s:
                job = s.get(Job, job_id)
                task = s.get(AgentTask, job_id)
                sinks = {"task_output": task_output(job, task), "task_memory": task.memory,
                         "checkpoint_tabs": task.memory.get("tabs"), "execution": job.execution_state}
                for cls in (AgentStep, PageVisit, AutomationEvent):
                    sinks[cls.__name__] = [output(x) for x in s.scalars(select(cls).where(cls.job_id==job_id))]
                found = [name for name, sink in sinks.items() if marker in json.dumps(sink, default=str)]
                print(json.dumps({"case":field, "model_payload_exposure":any(prompts), "proposals":len(prompts),
                                  "landed":marker in page.url, "stored":found}), flush=True)
            await ctx.close()
        await browser.close()
    engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

