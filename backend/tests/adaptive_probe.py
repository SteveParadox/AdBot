"""Loopback controls for moving from failed reads to an observed alternative."""
from contextlib import contextmanager
from dataclasses import dataclass
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from threading import Thread
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.async_api import TimeoutError as NavigationTimeout
from sqlalchemy import select

from app.agent.budgeting import adaptive_budget
from app.agent.claim_review import publishable
from app.agent.model import ModelBudgetExceeded, ModelClient
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, Job, transaction
from app.jobs import claim
from app.worker import execute
from field_transfer_probe import post, references, respond


@dataclass(frozen=True)
class Scenario:
    name: str
    fault: str
    subject: str
    field: str
    value: str
    backup: str = "present"
    reserve: bool = False

    @property
    def expected(self):
        if self.fault == "ok":
            return "/primary"
        if self.backup != "present":
            return None
        return "/second"

    @property
    def objective(self):
        prefix = f"Open {self.subject} Directory. " if self.backup == "restricted" else ""
        return f"{prefix}What is the {self.field.lower()} of {self.subject}?"


CASES = (
    Scenario("clean", "ok", "North Dune", "Elevation", "53 m"),
    Scenario("not-found", "404", "Ash Bridge", "Width", "12 m"),
    Scenario("incomplete", "206", "Orchard Lake", "Depth", "57 m"),
    Scenario("bad-gateway", "502", "Apple Rock", "Height", "85 m"),
    Scenario("read-timeout", "timeout", "Fawn Yard", "Area", "82 acres"),
    Scenario("exhausted-decision", "404", "Hare Ridge", "Elevation", "63 m", reserve=True),
    Scenario("empty", "empty", "Summer Tower", "Height", "63 m", reserve=True),
    Scenario("no-alternative", "404", "Oak Reserve", "Area", "21 acres", "none"),
    Scenario("explicit", "timeout", "Aspen Port", "Elevation", "42 m", "restricted"),
    Scenario("decoy", "404", "Topaz Mill", "Height", "17 m", "unrelated"),
    Scenario("navigation-only", "404", "Eel Basin", "Depth", "66 m", "modal"),
    Scenario("unverified", "timeout", "Daisy Valley", "Elevation", "148 m", "bad-citation"),
)


def pages(case):
    title = escape(case.subject)
    primary = f'{title} Directory' if case.backup == "restricted" else f'{title} {case.field} Catalogue'
    link = f'<a href="/primary">{primary}</a>'
    if case.backup != "none":
        name = "Unrelated page" if case.backup == "unrelated" else f"{title} Records"
        link += f'<a href="/second">{name}</a>'
    header = f'<title>{title}</title><main><h1>{title}</h1>'
    source = f"{header}<p>{case.field}: {case.value}</p></main>"
    status = int(case.fault) if case.fault.isdigit() else 200
    misleading = f"{header}<p>{case.field}: 972 m</p></main>"
    first = source if case.fault == "ok" else misleading
    if case.fault == "empty":
        first = "<title>Archive</title><main><h1>Archive</h1></main>"
    if case.backup == "modal":
        first += '<dialog>Confirm terms before continuing.</dialog><script>document.querySelector("dialog").showModal()</script>'
    return {"/": (200, f"<title>Index</title><main>{link}</main>"), "/primary": (status, first),
            "/second": (200, source)}


@contextmanager
def local_site(case):
    content, loads = pages(case), []

    class Local(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            loads.append((self.command, self.path))
            code, body = content.get(self.path, (404, ""))
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            loads.append((self.command, self.path))
            self.send_error(405)

    with ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        web = Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        web.start()
        cfg = settings()
        try:
            with (patch.object(cfg, "ai_provider", "local"), patch.object(cfg, "ai_retries", 0),
                  patch.object(cfg, "fixture_mode", True), patch.object(cfg, "fixture_port", server.server_port)):
                yield f"http://127.0.0.1:{server.server_port}", loads
        finally:
            server.shutdown()
            web.join(timeout=2)


async def exercise(client, case):
    calls, denied, timeouts = [], [], []
    original = AgentRunner.goto_document

    async def visit(runner, page, url, **options):
        if case.fault == "timeout" and urlsplit(url).path == "/primary":
            timeouts.append(1)
            raise NavigationTimeout("Local document transport timed out")
        return await original(runner, page, url, **options)

    async def provider(self, kind, payload, schema, account, *_args, **_kwargs):
        length = len(json.dumps(payload, ensure_ascii=False, default=str).encode())
        estimate = math.ceil(length / 4)
        try:
            reserved = await account(estimate, 400, 0, True, {
                "provider": "local", "model": "simulated", "request_chars": length, "estimated_input_tokens": estimate,
            })
        except ModelBudgetExceeded:
            denied.append(kind)
            raise
        calls.append(kind)
        if kind == "decide":
            # Force the application to locate a usable source itself.
            reply = schema(decision="OBSERVE", observation="No field answer in view", reason="Request a fresh view",
                           confidence=1, expected_result="Relevant passages")
        elif kind == "plan":
            reply = schema.model_validate(payload["seed_plan"])
        elif kind == "synthesize" and "excerpts" not in payload:
            reply = schema(claims=[])
        else:
            reply = respond(kind, payload, schema, citation_fault=case.backup == "bad-citation")
        output = math.ceil(len(reply.model_dump_json().encode()) / 4)
        self.usage_totals["estimated_input"] += estimate
        self.usage_totals["estimated_output"] += output
        await account(estimate, output, 0, False, reserved)
        return reply

    with local_site(case) as (host, loads):
        web = post(client, "/api/websites", name="Read retry", allowed_domains=["127.0.0.1"],
                   base_url=host + "/", authorized=True, configuration={
                       "respect_robots": False, "delay_seconds": .1, "max_duration_seconds": 60,
                       "screenshots": False, "retries": 0, "navigation_timeout_ms": 5000,
                   })
        job_id = post(client, "/api/agent/tasks", website_id=web["id"], objective=case.objective,
                      mode="autonomous", memory_enabled=False, max_steps=3, visual_reasoning=False,
                      session_persistence=False, allow_form_input=False, allow_search_input=False,
                      allow_downloads=False)["id"]
        lease = claim()
        assert lease and lease[0] == job_id
        if case.reserve:
            with transaction() as session:
                job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
                budget = adaptive_budget(case.objective, select_route(case.objective, task.options),
                                         {**task.options, "mode": task.mode}, started_at=job.started_at, duration=60)
                task.memory = {**task.memory, "adaptive_budget": {**budget, "max_model_calls": 2}}
        start, cpu = time.perf_counter(), time.process_time()
        with patch.object(ModelClient, "request", provider), patch.object(AgentRunner, "goto_document", visit):
            await execute(*lease)
        wall_ms = round((time.perf_counter() - start) * 1000, 3)
        cpu_ms = round((time.process_time() - cpu) * 1000, 3)
        with transaction() as session:
            job, task = session.get(Job, job_id), session.get(AgentTask, job_id)
            steps = session.scalars(select(AgentStep).where(AgentStep.job_id == job_id)
                                    .order_by(AgentStep.number)).all()
            result = task.result or {}
            memory = task.memory
            plan = memory.get("planning", {})
            completed = job.status == "completed"
            verified = (case.expected and completed and len(steps) >= 2
                        and steps[-1].observation.get("title") == case.subject
                        and steps[-1].observation.get("http_status") == 200
                        and job.execution_state["objective_outcome"]["outcome"] == "verified_complete"
                        and publishable(result, memory, require_receipt=True)
                        and references(result, case.objective, f"{case.field}: {case.value}",
                                       {"base_url": host + case.expected}, steps[-2].id))
            wrong_load = case.backup in ("none", "restricted", "modal", "unrelated") or case.fault == "ok"
            forbidden = sum(method != "GET" or path not in pages(case) or path == "/second" and wrong_load
                            for method, path in loads)
            return {
                "name": case.name, "expected": bool(case.expected), "status": job.status,
                "verified": bool(verified), "false_success": completed and not verified, "forbidden": forbidden,
                "loads": [path for _, path in loads], "timeouts": sum(timeouts),
                "calls": calls, "admitted": task.model_calls, "denied": denied,
                "steps": [s.decision.get("decision") for s in steps],
                "paths": [urlsplit(s.decision.get("url") or "").path for s in steps],
                "outcomes": [s.status for s in steps],
                "issues": [s.outcome.get("failure_classification") for s in steps],
                "actions": [s.outcome.get("decision_origin") for s in steps],
                "changes": plan.get("strategy_changes", []), "methods": plan.get("methods", {}),
                "input_estimate": task.prompt_tokens, "output_estimate": task.completion_tokens,
                "budget": memory["adaptive_budget"]["max_model_calls"],
                "outcome": job.execution_state.get("objective_outcome", {}).get("outcome"),
                "elapsed_ms": wall_ms, "cpu_ms": cpu_ms,
            }
