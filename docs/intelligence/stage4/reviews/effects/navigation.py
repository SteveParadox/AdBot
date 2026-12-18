"""Redirects after a direct navigation, ordinary link, scripted control or native GET form."""
import asyncio
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import AsyncMock


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        path = self.path.partition("?")[0]
        seen[path] += 1
        if path == "/hop":
            self.send_response(302)
            self.send_header("Location", destination)
            self.end_headers()
            return
        if path == "/":
            body = {
                "NAVIGATE": '<a href="/hop">Show status</a>',
                "link": '<a href="/hop">Show status</a>',
                "button": """<button onclick="location.href='/hop'">Show status</button>""",
                "form": '<form action="/hop" method="get"><button>Show status</button></form>',
            }[mode]
        else:
            body = "<p>Current warehouse status is open.</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(("<main>" + body + "</main>").encode())


class Stop(BaseException):
    pass


async def run(port):
    global mode, destination
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.contracts import TaskInput, Decision
    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, Base, Job, Website, engine, transaction
    from app.schemas import TargetConfig
    Base.metadata.create_all(engine)
    origin = f"http://127.0.0.1:{port}"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for mode in ["NAVIGATE", "link", "button", "form"]:
            for destination in ["/permitted", "/excluded"]:
                seen.clear()
                cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=60,
                                   excluded_patterns=[origin + "/excluded"]).model_dump()
                token = secrets.token_hex(14)
                with transaction() as s:
                    site = Website(name="Trial", owner="user", base_url=origin+"/", allowed_domains=["127.0.0.1"], configuration=cfg)
                    s.add(site)
                    s.flush()
                    job = Job(owner="user", website_id=site.id, job_type="agent", status="running", lease_token=token,
                              lease_until=time.time()+60, started_at=time.time(),
                              snapshot={"base_url": site.base_url, "configuration": cfg, "allowed_domains": site.allowed_domains})
                    s.add(job)
                    s.flush()
                    job_id = job.id
                    goal = "Open the warehouse status, then check availability."
                    opts = TaskInput(website_id=site.id, objective=goal, mode="autonomous", max_steps=6,
                                     max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                     session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                    s.add(AgentTask(job_id=job_id, objective=goal, mode="autonomous", options=opts))
                ctx = await browser.new_context(service_workers="block")
                page = await ctx.new_page()
                r = AgentRunner(job_id, token)
                r.screenshot = AsyncMock(return_value=None)
                dispatched = 0

                async def fake(kind, payload, schema, observation=None, **kwargs):
                    nonlocal dispatched
                    if kind == "plan":
                        return schema.model_validate(payload["seed_plan"])
                    if kind != "decide" or dispatched:
                        raise Stop
                    dispatched += 1
                    common = dict(observation="Status destination", confidence=1.0, reason="See status",
                                  expected_result="Status", expected_text="Current warehouse status is open.")
                    if mode == "NAVIGATE":
                        return Decision(decision="NAVIGATE", url=origin+"/hop", **common)
                    button = next(e for e in observation["elements"] if e["role"] in {"link", "button"})
                    return Decision(decision="CLICK", target={"element_id": button["element_id"]}, **common)

                r.ask_model = fake
                error = None
                try:
                    await r.execute_steps(page, ctx)
                except Stop:
                    pass
                except Exception as exc:
                    error = type(exc).__name__
                with transaction() as s:
                    job = s.get(Job, job_id)
                    first = s.scalar(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number).limit(1))
                    record = {
                        "case": mode+"_"+destination.strip("/"), "route": r.memory.get("execution_route",{}).get("name"),
                        "proposals": dispatched, "hops": seen["/hop"], "reached_allowed": seen["/permitted"],
                        "reached_excluded": seen["/excluded"], "step": first.status if first else None,
                        "error": error, "uncertain": bool(job.execution_state.get("uncertain_effect")),
                    }
                    print(json.dumps(record, sort_keys=True), flush=True)
                    if os.getenv("DEBUG_TRIAL") and first:
                        print(record["case"], (first.outcome.get("cause") or first.outcome.get("error") or "")[:140], file=sys.stderr)
                await ctx.close()
        await browser.close()
    engine.dispose()


if __name__ == "__main__":
    seen = Counter()
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

