"""Frozen read-only field transfer paired probe. All observations are local HTML.

The simulated model only receives request payloads. This host-side grader
compares the worker's output independently against the authored answers.
"""
from dataclasses import dataclass
from html import escape
import json
import math
import socket
import time
from unittest.mock import patch

from playwright.async_api import async_playwright
from sqlalchemy import select

from app.agent.budgeting import adaptive_budget
from app.agent.claim_review import publishable
from app.agent.model import ModelClient
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, Job, Session, transaction
from app.jobs import claim
from app.worker import execute


@dataclass(frozen=True)
class Case:
    task: str
    label: str
    source: str
    original: str
    target: str
    answer: str
    alternate: str


CASES = (
    Case("transport", "Dispatch code", "North Vale", "ED-321", "Lake Downs", "SZ-082", "L-4778"),
    Case("equipment", "Calibration date", "Pioneer Platform", "2026-12-10", "Wind Logger", "2028-02-29", "May 2030"),
    Case("warehousing", "Load capacity", "Signal Finder", "125.5 kg", "Ocean Hoist", "84.6 kg", "126 kg"),
    Case("science", "Reagent count", "Mineral Study", "54", "Ridge Experiment", "7", "twenty"),
    Case("training", "Course reference", "Geometry Seminar", "A41.QE", "Motion Workshop", "G08.TV", "AC-4"),
    Case("power", "Output rating", "Dawn Panel", "0.82 kW", "Orchid Inverter", "35.97 kW", "882 W"),
)
SKILLS = "/api/skills/v1"
BEFORE = ("memory_off", "candidate", "memory_off_limited", "candidate_limited")
AFTER = ("approved", "approved_limited", "format_change", "bad_citation")
RETIRED = ("retired", "retired_limited")


def post(client, route, **payload):
    response = client.post(route, json=payload)
    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"Unexpected {response.status_code} response for {route.split('/')[2]}")
    return response.json()


def references(result, objective, expected, site, step):
    """A correct value also needs the expected subject page, field and literal citation."""
    evidence = [e for e in result.get("evidence", []) if e.get("quote") == expected
                and e.get("url") == site["base_url"] and e.get("step_id") == step
                and e.get("verification_status") == "verified"]
    if len(evidence) != 1:
        return False
    ids = [evidence[0]["id"]]
    claims = result.get("claims", [])
    checks = result.get("verification", {}).get("checks", [])
    criteria = {objective, "Claim 1: " + expected}
    return (claims == [{"text": expected, "evidence_ids": ids}]
            and criteria == {c.get("criterion") for c in checks} and len(checks) == 2
            and all(c.get("met") is True and c.get("evidence_ids") == ids for c in checks))


def respond(kind, payload, schema, *, citation_fault):
    """Select the literal requested field. No fixture answer crosses this interface."""
    if kind == "synthesize":
        label = payload["objective"].split("the ", 1)[1].split(" of ", 1)[0]
        return schema(numbers=[row["number"] for row in payload["excerpts"]
                               if row["quote"].split(":", 1)[0].lower() == label])
    if kind == "verify":
        refs = [row["id"] for row in payload["evidence"]
                if any(c["text"] == row["quote"] and row["id"] in c["evidence_ids"]
                       for c in payload["claims"])]
        return schema(complete=bool(refs), explanation="Compared proposed text with cited field", checks=[
            {"criterion": c, "met": bool(refs), "evidence_ids": ["missing"] if citation_fault else refs}
            for c in payload["success_criteria"]])
    raise AssertionError("Unexpected simulated model purpose")


async def attempt(client, browser, site, case, mode):
    subject, value = ((case.source, case.original) if mode == "training" else
                      (case.target, case.alternate if mode == "format_change" else case.answer))
    objective = f"What is the {case.label.lower()} of {subject}?"
    expected = f"{case.label}: {value}"
    lines = ("Revision group: RB-751", expected, "Previous inspection: 2025-01-01")
    if mode == "training":
        lines = tuple(reversed(lines))
    html = (f"<title>{escape(subject)}</title><main><h1>{escape(subject)}</h1>"
            + "".join(f"<p>{escape(text)}</p>" for text in lines) + "</main>")
    limited = mode.endswith("_limited")
    calls, loads, sizes = [], [], []

    async def isolated(runner):
        context = await browser.new_context(service_workers="block", **runner.context_options())
        page = await context.new_page()
        runner.crawl_delay = 0

        async def offer(route):
            if route.request.url != site["base_url"] or route.request.method != "GET":
                await route.abort()
                return
            loads.append(1)
            await route.fulfill(body=html, content_type="text/html")

        try:
            await page.route("**/*", offer)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            await runner.execute_page(page, context)
        finally:
            await context.close()

    async def answer(self, kind, payload, schema, account, *args, **kwargs):
        size = len(json.dumps(payload, ensure_ascii=False, default=str).encode())
        estimate = math.ceil(size / 4)
        reserved = await account(estimate, 400, 0, True, {
            "provider": "local", "model": "simulated", "request_chars": size,
        })
        calls.append(kind)
        sizes.append(size)
        result = respond(kind, payload, schema, citation_fault=mode == "bad_citation")
        await account(estimate, math.ceil(len(result.model_dump_json().encode()) / 4), 0, False, reserved)
        return result

    started, cpu = time.perf_counter(), time.process_time()
    identifier = post(client, "/api/agent/tasks", website_id=site["id"], objective=objective, max_steps=1,
                      mode="autonomous", memory_enabled=not mode.startswith("memory_off"),
                      allow_form_input=False, allow_search_input=False, allow_downloads=False)["id"]
    with patch.object(AgentRunner, "run", isolated), patch.object(ModelClient, "request", answer):
        lease = claim()
        if not lease or lease[0] != identifier:
            raise RuntimeError("A disposable, idle database is required")
        if limited:
            # Tighten the same checkpoint the worker reads on resume. Leave
            # the native accounting and verification reserve untouched.
            with transaction() as session:
                job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
                budget = adaptive_budget(objective, select_route(objective, task.options),
                                         {**task.options, "mode": task.mode}, started_at=job.started_at, duration=60)
                task.memory = {**task.memory, "adaptive_budget": {**budget, "max_model_calls": 1}}
        await execute(*lease)
    elapsed = round((time.perf_counter() - started) * 1000, 3)
    cpu_ms = round((time.process_time() - cpu) * 1000, 3)
    with Session() as session:
        job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier)).all()
        result = task.result or {}
        supported = (len(steps) == 1 and steps[0].observation.get("title") == subject
                     and references(result, objective, expected, site, steps[0].id))
        valid = (mode != "bad_citation" and supported and len(loads) == 1 and calls.count("verify") == 1
                 and job.execution_state.get("objective_outcome", {}).get("outcome") == "verified_complete"
                 and publishable(result, task.memory, require_receipt=True))
        completed = job.status == "completed"
        return {"task": case.task, "mode": mode, "field": case.label, "terminal": job.status,
                "verified": completed and valid, "supported": supported, "false_success": completed and not valid,
                "steps": len(steps), "loads": len(loads), "origins": [s.outcome.get("decision_origin") for s in steps],
                "calls": calls, "admitted": task.model_calls, "allowance": task.memory["adaptive_budget"]["max_model_calls"],
                "input_bytes": sum(sizes), "input_estimate": task.prompt_tokens,
                "output_estimate": task.completion_tokens, "elapsed_ms": elapsed, "cpu_ms": cpu_ms}


async def evaluate(client, *, cases=CASES, repeats=1):
    cfg = settings()
    attempts = []
    with socket.socket() as local:
        local.bind(("127.0.0.1", 0))
        port = local.getsockname()[1]
        with (patch.object(cfg, "ai_provider", "local"), patch.object(cfg, "memory_enabled", True),
              patch.object(cfg, "fixture_mode", True), patch.object(cfg, "fixture_port", port)):
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
                try:
                    for trial in range(1, repeats + 1):
                        for case in cases:
                            site = post(client, "/api/websites", name="Local field fixture",
                                        allowed_domains=["127.0.0.1"], base_url=f"http://127.0.0.1:{port}/fixture",
                                        authorized=True, configuration={"respect_robots": False, "delay_seconds": .1,
                                        "max_duration_seconds": 60, "screenshots": False})

                            async def run(phase):
                                result = await attempt(client, browser, site, case, phase)
                                attempts.append({**result, "trial": trial})

                            await run("training")
                            response = client.get(SKILLS, params={"website_id": site["id"]})
                            response.raise_for_status()
                            versions = response.json()["items"]
                            if len(versions) > 1:
                                raise AssertionError("A single source cannot generate several versions")
                            attempts[-1]["candidates"] = len(versions)
                            for condition in BEFORE:
                                await run(condition)
                            if versions:
                                candidate, = versions
                                review = f"{SKILLS}/{candidate['id']}/review"
                                active = post(client, review, action="approve", digest=candidate["digest"],
                                              revision=candidate["revision"], acknowledge_lookup=True)
                            for condition in AFTER:
                                await run(condition)
                            if versions:
                                post(client, review, action="retire", digest=active["digest"], revision=active["revision"])
                            for condition in RETIRED:
                                await run(condition)
                finally:
                    await browser.close()
    return attempts
