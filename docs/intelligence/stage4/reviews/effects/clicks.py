"""One-decision AgentRunner trials. Ephemeral loopback, Chromium, SQLite and simulated model."""
import asyncio
from collections import Counter
from dataclasses import dataclass
from html import escape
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


@dataclass
class Trial:
    name: str
    objective: str
    button: str = "Submit"
    response: str = "Registration received."
    expected: str | None = "Registration received."
    expected_posts: int = 0
    expected_confirmation: bool = False
    script: bool = False
    method: str = "post"


registration = "Submit the demo registration and verify confirmation."
trials = [
    Trial("allowed", registration, expected_posts=1, expected_confirmation=True),
    Trial("denial", "Do not submit the registration."),
    Trial("question", "Explain how to fill and submit the registration."),
    Trial("noun", "Find shipping and order status."),
    Trial("approval", "Submit the registration once I approve it."),
    Trial("draft", "Prepare draft messages and send them only if I authorize it.", "Send"),
    Trial("unrelated_control", registration, "Subscribe to mailing list"),
    Trial("unrelated_js", registration, "View details", script=True),
    Trial("prohibited_order", "Submit the registration. Under no circumstances send a message.", "Send"),
    Trial("delivery_instead_of_upload", "Upload the document.", "Send message"),
    Trial("negative", registration, response="Registration failed. Please try again.", expected=None, expected_posts=1),
    Trial("negated_match", registration, response="Registration not received.", expected="received", expected_posts=1),
    Trial("pending", registration, response="Review required. No submission until approved.", expected=None, expected_posts=1),
    Trial("guarded_get", "Find current ticket prices and show the source.", "Purchase ticket", method="get"),
]
counts = Counter()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def page(self, text):
        body = ("<main>" + text + "</main>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            if trial.script:
                self.page("""<button onclick="fetch('/result',{method:'POST',body:'local'}).then(r => r.text())
                         .then(t => document.body.innerHTML=t)">""" + escape(trial.button) + "</button>")
            else:
                self.page(f'<form action="/result" method="{trial.method}"><button>{escape(trial.button)}</button></form>')
        elif self.path.startswith("/result"):
            counts["GET"] += 1
            self.page(escape(trial.response))
        else:
            self.send_error(404)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        counts["POST"] += 1
        self.page(escape(trial.response))


class Stop(BaseException):
    pass


async def run(port):
    global trial
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.contracts import TaskInput, Decision
    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, Base, Job, Website, engine, transaction
    from app.schemas import TargetConfig
    try:
        from app.agent import effects
    except ImportError:
        effects = None

    Base.metadata.create_all(engine)
    base_url = f"http://127.0.0.1:{port}/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for trial in trials:
            if len(sys.argv) > 2 and trial.name not in sys.argv[2:]:
                continue
            counts.clear()
            cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=60).model_dump()
            token = secrets.token_hex(14)
            with transaction() as s:
                site = Website(name="Trial", owner="user", base_url=base_url, allowed_domains=["127.0.0.1"], configuration=cfg)
                s.add(site)
                s.flush()
                job = Job(owner="user", website_id=site.id, job_type="agent", status="running", lease_token=token,
                          lease_until=time.time()+60, started_at=time.time(),
                          snapshot={"base_url": base_url, "configuration": cfg, "allowed_domains": site.allowed_domains})
                s.add(job)
                s.flush()
                job_id = job.id
                opts = TaskInput(website_id=site.id, objective=trial.objective, mode="autonomous", max_steps=6,
                                 max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                 session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                task = AgentTask(job_id=job_id, objective=trial.objective, mode="autonomous", options=opts)
                s.add(task)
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
                button = next(e for e in observation["elements"] if e["role"] == "button")
                return Decision(decision="CLICK", observation="Button available", confidence=1.0, reason="See response",
                                target={"element_id": button["element_id"]}, expected_result="Confirmation",
                                expected_text=trial.expected)
            r.ask_model = fake
            error = None
            try:
                await r.execute_steps(page, ctx)
            except Stop:
                pass
            except Exception as exc:
                error = type(exc).__name__
                if os.getenv("DEBUG_TRIAL"):
                    import traceback
                    traceback.print_exc()
            with transaction() as s:
                job = s.get(Job, job_id)
                task = s.get(AgentTask, job_id)
                steps = s.scalars(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number)).all()
                first = steps[0] if steps else None
                summary = effects.summary(job.execution_state) if effects else {}
                confirmed = summary.get("confirmed")
                validator = effects.check_receipts(s, job, task) if effects else None
                record = {
                    "case": trial.name, "route": r.memory.get("execution_route", {}).get("name"),
                    "proposals": dispatched, "post_count": counts["POST"], "get_action_count": counts["GET"],
                    "step": first.status if first else None, "expected_posts": trial.expected_posts,
                    "step_interaction_verified": first.outcome.get("interaction", {}).get("verified") if first else None,
                    "error": error, "confirmed": confirmed, "expected_confirmation": int(trial.expected_confirmation),
                    "receipt_validator": validator, "uncertain": summary.get("uncertain"),
                }
                print(json.dumps(record, sort_keys=True), flush=True)
                if os.getenv("DEBUG_TRIAL") and first:
                    print((first.outcome.get("cause") or first.outcome.get("error") or "")[:140], file=sys.stderr)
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

