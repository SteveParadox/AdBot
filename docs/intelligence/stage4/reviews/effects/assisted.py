"""Real approved keyboard submission and declined-control trials on an unchanged local document."""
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
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clicks


class TrialHandler(clicks.Handler):
    def do_GET(self):
        self.page('<form action="/result" method="POST"><button autofocus>Submit</button></form>')


async def run(port):
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.api import review
    from app.agent.contracts import TaskInput, Decision, ReviewInput
    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, Base, Job, Website, engine, transaction
    from app.schemas import TargetConfig
    from app.worker import execute

    Base.metadata.create_all(engine)
    origin = f"http://127.0.0.1:{port}/"
    clicks.trial = clicks.trials[0]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for index, permission in enumerate((True, True, True, False)):
            clicks.counts.clear()
            cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=25).model_dump()
            token = secrets.token_hex(14)
            with transaction() as s:
                site = Website(name="Trial", owner="user", base_url=origin, allowed_domains=["127.0.0.1"], configuration=cfg)
                s.add(site)
                s.flush()
                job = Job(owner="user", website_id=site.id, job_type="agent", status="running", lease_token=token,
                          lease_until=time.time()+60, started_at=time.time(),
                          snapshot={"base_url": origin, "configuration": cfg, "allowed_domains": site.allowed_domains})
                s.add(job)
                s.flush()
                job_id = job.id
                opts = TaskInput(website_id=site.id, objective=clicks.registration, mode="assisted", max_steps=6,
                                 max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                 session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                s.add(AgentTask(job_id=job_id, objective=clicks.registration, mode="assisted", options=opts))
            ctx = await browser.new_context(service_workers="block")
            page = await ctx.new_page()
            granted, proposed, at_send = False, False, None

            async def approve():
                nonlocal granted
                while True:
                    with transaction() as s:
                        step = s.get(AgentTask, job_id).pending_step_id
                    if step:
                        granted = review(job_id, ReviewInput(step_id=step, approved=permission), "user")["accepted"]
                        return
                    await asyncio.sleep(.025)

            async def task_run(r):
                r.screenshot = AsyncMock(return_value=None)
                if hasattr(r, "reserve_effect"):
                    original = r.reserve_effect
                    async def dispatch(*args, **kwargs):
                        nonlocal at_send
                        with transaction() as s:
                            at_send = s.get(Job, job_id).status
                        return await original(*args, **kwargs)
                    r.reserve_effect = dispatch

                async def fake(kind, payload, schema, observation=None, **kwargs):
                    nonlocal proposed
                    if kind == "plan":
                        return schema.model_validate(payload["seed_plan"])
                    if proposed or kind != "decide":
                        raise RuntimeError("End of approval probe")
                    proposed = True
                    button = next(e for e in observation["elements"] if e["role"] == "button")
                    return Decision(decision="PRESS_KEY", key="Enter", target={"element_id": button["element_id"]},
                                    observation="Current focused button", reason="Inspect response", expected_result="Confirmation",
                                    expected_text=clicks.trial.response, confidence=1)
                r.ask_model = fake
                await r.execute_page(page, ctx)

            handling = asyncio.create_task(approve())
            try:
                with patch.object(AgentRunner, "run", task_run):
                    await execute(job_id, token)
            finally:
                handling.cancel()
                await asyncio.gather(handling, return_exceptions=True)
            with transaction() as s:
                step = s.scalar(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number).limit(1))
                record = {"case": f"assisted-{index}", "approved": permission, "review_received": granted,
                          "post_count": clicks.counts["POST"], "step": step.status if step else None,
                          "status_at_handoff": at_send}
                print(json.dumps(record, sort_keys=True), flush=True)
                if os.getenv("DEBUG_TRIAL") and step:
                    print((step.outcome.get("cause") or step.outcome.get("error") or "")[:140], file=sys.stderr)
            await ctx.close()
        await browser.close()
    engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), TrialHandler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

