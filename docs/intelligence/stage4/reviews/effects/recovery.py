"""Synthetic worker crash after committed form. Tries one duplicate with rotated form metadata."""
import asyncio
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
from unittest.mock import AsyncMock, patch


@dataclass
class Case:
    name: str
    objective: str
    first: str = "Submit"
    second: str = "Submit"
    rotate: bool = True
    interrupt: str = "committed"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, text):
        body = ("<main>" + text + "</main>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in {"/", "/process"}:
            count = len(writes)
            button = case.second if count else case.first
            ack = "Registration received for Ada." if count else ""
            salt = count if case.rotate else 0
            self.send(f'<p>{ack}</p><form action="/process" method="post">'
                      f'<input type="hidden" name="nonce" value="{salt}">'
                      f'<input type="hidden" name="name" value="Ada">'
                      f'<button>{button}</button></form>')
        else:
            self.send_error(404)

    def do_POST(self):
        payload = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        # Every accepted request represents the exact same registration.
        if self.path == "/process" and b"name=Ada" in payload:
            writes.append(True)
            self.do_GET()
        else:
            self.send_error(400)


async def run(port):
    global case
    os.environ.update(ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_FIXTURE_MODE="true",
                      ADBOT_AUTHORIZED_DOMAINS="127.0.0.1", ADBOT_FIXTURE_PORT=str(port), ADBOT_DATABASE_URL="sqlite:///probe.db")
    from playwright.async_api import async_playwright
    from sqlalchemy import select
    from app.agent.contracts import TaskInput, Decision
    from app.agent.runner import AgentRunner
    from app.db import AgentStep, AgentTask, Base, Job, Website, engine, transaction
    from app.schemas import TargetConfig
    from app.worker import execute
    from app.browser import BrowserCrashed
    from app.jobs import claim, recover_expired
    try:
        from app.agent import effects
    except ImportError:
        effects = None

    Base.metadata.create_all(engine)
    url = f"http://127.0.0.1:{port}/"
    single = "Submit the demo registration once and verify confirmation."
    coordinated = "Register Ada and submit the demo registration once."
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for case in [
            Case("same_body", single, rotate=False),
            Case("rotated", single),
            Case("overlap_duplicate", coordinated, first="Register"),
            Case("related_synonyms", "Complete and submit one registration for Ada.", first="Complete"),
            Case("two_names", "Submit one registration for Ada and register her once.", second="Register"),
            Case("lease_expiry", coordinated, first="Register", interrupt="expired"),
        ]:
            if len(sys.argv) > 2 and case.name not in sys.argv[2:]:
                continue
            writes.clear()
            cfg = TargetConfig(respect_robots=False, navigation_timeout_ms=5000, max_duration_seconds=90).model_dump()
            with transaction() as s:
                site = Website(name="Trial", owner="user", base_url=url, allowed_domains=["127.0.0.1"], configuration=cfg)
                s.add(site)
                s.flush()
                job = Job(owner="user", website_id=site.id, job_type="agent", status="queued",
                          snapshot={"base_url": url, "configuration": cfg, "allowed_domains": site.allowed_domains})
                s.add(job)
                s.flush()
                job_id = job.id
                opts = TaskInput(website_id=site.id, objective=case.objective, mode="autonomous", max_steps=12,
                                 max_tokens=10000, memory_enabled=False, visual_reasoning=False,
                                 session_persistence=False, allow_form_input=True, allow_search_input=False).model_dump()
                s.add(AgentTask(job_id=job.id, objective=case.objective, mode="autonomous", options=opts))
            decision_count = 0
            status = []
            lease = claim()
            for attempt in range(2):
                if not lease:
                    break
                assert lease[0] == job_id
                ctx = await browser.new_context(service_workers="block")
                page = await ctx.new_page()
                async def task_run(r):
                    r.screenshot = AsyncMock(return_value=None)
                    async def fake(kind, payload, schema, observation=None, **kwargs):
                        nonlocal decision_count
                        if kind == "plan":
                            return schema.model_validate(payload["seed_plan"])
                        if kind != "decide":
                            raise RuntimeError("No more decisions planned")
                        if decision_count > attempt:
                            if not attempt:
                                if case.interrupt == "expired":
                                    with transaction() as s:
                                        from app.db import Lease
                                        s.get(Job, job_id).lease_until = 0
                                        for row in s.scalars(select(Lease).where(Lease.token == lease[1])):
                                            row.expires_at = 0
                                await ctx.close()
                                raise BrowserCrashed("Synthetic disconnect between decisions")
                            raise RuntimeError("End of duplicate probe")
                        decision_count += 1
                        button = next(e for e in observation["elements"] if e["role"] == "button")
                        return Decision(decision="CLICK", observation="Registration", reason="Observe response", confidence=1,
                                        target={"element_id": button["element_id"]}, expected_result="Confirmation",
                                        expected_text="Registration received for Ada." if not attempt else None)
                    r.ask_model = fake
                    await r.execute_page(page, ctx)
                with patch.object(AgentRunner, "run", task_run):
                    await execute(*lease)
                await ctx.close()
                if case.interrupt == "expired" and attempt == 0:
                    recover_expired()
                with transaction() as s:
                    status.append(s.get(Job, job_id).status)
                if not attempt:
                    lease = claim()
            with transaction() as s:
                job = s.get(Job, job_id)
                steps = s.scalars(select(AgentStep).where(AgentStep.job_id == job_id).order_by(AgentStep.number)).all()
                summary = effects.summary(job.execution_state) if effects else {}
                record = {
                    "case": case.name, "post_count": len(writes), "proposals": decision_count,
                    "steps": [row.status for row in steps], "expected_posts": 1,
                    "job_status": status, "receipts": summary,
                }
                print(json.dumps(record, sort_keys=True), flush=True)
                if os.getenv("DEBUG_TRIAL"):
                    print(case.name, job.error_message, [(s.outcome.get("cause") or s.outcome.get("error") or "")[:120] for s in steps], file=sys.stderr)
        await browser.close()
    engine.dispose()


if __name__ == "__main__":
    writes = []
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as wd, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        os.chdir(wd)
        try:
            asyncio.run(run(srv.server_port))
        finally:
            srv.shutdown()
            os.chdir(Path(__file__).resolve().parent)

