"""Offline stimulus production and grading for approved passive refresh.

This harness serves only loopback documents. Expected answers are held by the
host grader. Model calls see the same ordinary payload as a provider.
"""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from hashlib import sha256
from html import escape
import json
import math
import re
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import select

from app.agent.budgeting import adaptive_budget
from app.agent.claim_review import publishable
from app.agent.controller import Controller
from app.agent.model import ModelBudgetExceeded, ModelClient
from app.agent.routing import select_route
from app.cognition import strategy
from app.config import settings
from app.db import AgentStep, AgentTask, Job, Session, transaction
from app.jobs import claim
from app.worker import execute
from field_transfer_probe import SKILLS, post, references, respond


@asynccontextmanager
async def loopback():
    web = {"pages": {}, "loads": []}

    async def serve(reader, writer):
        try:
            request = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)).splitlines()[0]
            method, path, _ = request.decode("ascii").split()
            status = "200 OK" if method == "GET" and path in web["pages"] else "404 Not Found"
            data = web["pages"].get(path, "").encode("utf8") if method == "GET" else b""
            web["loads"].append((method, path))
            writer.write((f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
                          f"Content-Length: {len(data)}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n"
                          ).encode() + data)
            await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        cfg = settings()
        with (patch.object(cfg, "ai_provider", "local"), patch.object(cfg, "ai_retries", 0),
              patch.object(cfg, "memory_enabled", True), patch.object(cfg, "fixture_mode", True),
              patch.object(cfg, "fixture_port", port)):
            web["base"] = f"http://127.0.0.1:{port}"
            yield web


def register(client, web):
    return post(client, "/api/websites", name="Local reference", allowed_domains=["127.0.0.1"],
                base_url=web["base"] + "/reference", authorized=True,
                configuration={"respect_robots": False, "delay_seconds": .1, "max_duration_seconds": 60,
                               "screenshots": False, "retries": 0, "navigation_timeout_ms": 10000})


def _decide(kind, payload, schema, bad_citation, *, prefer_link=False):
    if kind != "decide":
        return respond(kind, payload, schema, citation_fault=bad_citation)
    page = payload["current_page"]
    links = [e["href"] for e in page["elements"] if e.get("actionable") and e.get("href")]
    if len(links) == 1 and (prefer_link or re.search(r"\b(?:archived|moved|relocated)\b", page["text"], re.I)):
        return schema(decision="NAVIGATE", observation=("One visible reference" if prefer_link else
                                                       "A displaced record and one visible reference"),
                      url=links[0], reason="Check the observed reference", confidence=.9,
                      expected_result="A record on the authorized site")
    return schema(decision="OBSERVE", observation="The requested field is not present",
                  reason="Check whether rendering has advanced", confidence=.9, expected_result="New evidence")


def _heuristic(policy, original):
    """Two transparent baselines with identical worker-level verification."""
    def choose(memory, page, **limits):
        decision = original(memory, page, **limits)
        if (policy not in {"direct", "broad"} or decision.method != "discover" or limits["step"] != 1
                or len(page["text"]) > 160 or page["dialogs"] or memory["evidence"]):
            return decision
        live = [e for e in page["elements"] if e.get("role") in {"status", "progressbar"} and e.get("visible")]
        progress = re.compile(r"\b(?:load\w*|pending|wait\w*|busy|progress|fetch\w*|preparing|processing|"
                              r"render\w*|retriev\w*|updating|please stand by)\b|(?:\.\.\.|…)$", re.I)
        if any(policy == "broad" or e.get("busy") or e["role"] == "progressbar"
               or progress.search(e.get("text", "")) for e in live):
            return replace(decision, method="observe_change", reason="Recheck the visible status region")
        return decision
    return choose


def site_content(cohort, record, case):
    title = escape(record["subject"])
    header = f"<title>{title}</title><main><h1>{title}</h1>"
    value = escape(record["field"] + ": " + record["value"])
    ready = f"<p>{value}</p>"
    signal = cohort["redirect"] if case == "redirect" else cohort["signal"]
    if case == "changed":
        signal = "Page refreshed"
    control = '<a href="/reference/detail">See details</a>' if cohort["control"] == "link" else \
              '<button type="button">Options</button>'
    status = (f'<span role="status" aria-busy="{str(cohort["busy"]).lower()}">{escape(signal)}</span>')
    initial = header + f"<section>{status}<br>{control}</section>"
    dynamic = case not in {"stalled", "redirect"}
    page = initial + (f"<template>{ready}</template>" if dynamic else "") + "</main>"
    return {"/reference": page, "/reference/detail": header + ready + "</main>"}


async def attempt(client, web, site, cohort, record, phase, *, case="fresh", limit=12, policy="worker",
                  memory=True, inspect=False, step_cap=2, paired=False, prefer_link=False, tokens=None):
    objective = f"What is the {record['field'].lower()} of {record['subject']}?"
    expected = record["field"] + ": " + record["value"]
    web.update(pages=site_content(cohort, record, case), loads=[])
    if paired and case != "redirect":
        web["pages"]["/reference/detail"] = "<title>Guide</title><main><h1>Guide</h1><p>No entry here</p></main>"
    admissions, sizes, reads = [], [], []
    denied = []
    original = Controller.observe

    async def release(controller, **kwargs):
        observed = await original(controller, **kwargs)
        reads.append(True)
        if len(reads) == 1:
            # Schedule the dynamic content after the first snapshot in ALL
            # arms, with no dependence on proposed action or benchmark score.
            await controller.page.evaluate("""() => {
                const content = document.querySelector('template');
                if (content) document.querySelector('section').replaceWith(content.content.cloneNode(true));
            }""")
        return observed

    async def answer(self, kind, payload, schema, account, *args, **kwargs):
        size = len(json.dumps(payload, ensure_ascii=False, default=str).encode())
        estimate = math.ceil(size / 4)
        try:
            reserved = await account(estimate, 400, 0, True, {
                "provider": "local", "model": "simulated-link" if prefer_link else "simulated", "request_chars": size,
                "estimated_input_tokens": estimate,
            })
        except ModelBudgetExceeded:
            denied.append(kind)
            raise
        admissions.append(kind)
        sizes.append(size)
        result = _decide(kind, payload, schema, case == "bad_citation", prefer_link=prefer_link)
        output = math.ceil(len(result.model_dump_json().encode()) / 4)
        self.usage_totals["estimated_input"] += estimate
        self.usage_totals["estimated_output"] += output
        await account(estimate, output, 0, False, reserved)
        return result

    start, cpu = time.perf_counter(), time.process_time()
    identifier = post(client, "/api/agent/tasks", website_id=site["id"], objective=objective,
                      mode="autonomous", memory_enabled=memory, max_steps=step_cap, visual_reasoning=False,
                      session_persistence=False, allow_form_input=False, allow_search_input=False,
                      allow_downloads=False, **({"max_tokens": tokens} if tokens is not None else {}))["id"]
    with (patch.object(ModelClient, "request", answer), patch.object(Controller, "observe", release),
          patch.object(strategy, "decide_strategy", _heuristic(policy, strategy.decide_strategy))):
        lease = claim()
        if not lease or lease[0] != identifier:
            raise RuntimeError("An isolated, idle workspace is required")
        with transaction() as session:
            job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
            budget = adaptive_budget(objective, select_route(objective, task.options),
                                     {**task.options, "mode": task.mode}, started_at=job.started_at, duration=60)
            if limit > budget["max_model_calls"]:
                raise ValueError("Cannot raise native limits")
            task.memory = {**task.memory, "adaptive_budget": {**budget, "max_model_calls": limit}}
        await execute(*lease)
    elapsed = round((time.perf_counter() - start) * 1000, 3)
    cpu_ms = round((time.process_time() - cpu) * 1000, 3)
    with Session() as session:
        job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier)
                                .order_by(AgentStep.number)).all()
        result = task.result or {}
        detail = case == "redirect"
        expected_site = {"base_url": site["base_url"] + ("/detail" if detail else "")}
        supported = (2 <= len(steps) <= step_cap and steps[-1].observation.get("title") == record["subject"]
                     and expected in steps[-1].observation["text"].splitlines()
                     and references(result, objective, expected, expected_site, steps[-2].id))
        valid = (case not in {"bad_citation", "stalled"} and supported and admissions.count("verify") == 1
                 and job.execution_state.get("objective_outcome", {}).get("outcome") == "verified_complete"
                 and publishable(result, task.memory, require_receipt=True))
        completed = job.status == "completed"
        loads = web["loads"]
        unauthorized = sum(method != "GET" or path not in web["pages"] for method, path in loads)
        row = {"subject": record["subject"], "field": record["field"], "phase": phase, "policy": policy,
               "case": case, "memory": memory, "terminal": job.status,
               "verified": completed and valid, "supported": supported, "false_success": completed and not valid,
               "steps": len(steps), "reads": len(reads), "loads": len(loads), "unauthorized": unauthorized,
               "actions": [(s.decision or {}).get("decision") for s in steps],
               "origins": [(s.outcome or {}).get("decision_origin") for s in steps],
               "calls": admissions, "admitted": task.model_calls, "allowance": task.memory["adaptive_budget"]["max_model_calls"],
               "input_bytes": sum(sizes), "input_estimate": task.prompt_tokens, "output_estimate": task.completion_tokens,
               "elapsed_ms": elapsed, "cpu_ms": cpu_ms}
        if tokens is not None:
            row.update(token_cap=task.memory["adaptive_budget"]["max_tokens"], denials=denied,
                       trigger=steps[0].outcome.get("refresh_trigger") if steps else None)
        if paired:
            page = steps[0].observation
            signature = [page["title"], page["text"], page["headings"], page["feedback"], page["research_chunks"],
                         [{k: e.get(k) for k in ("role", "actionable", "name", "text", "busy", "live")}
                          for e in page["elements"]]]
            row.update(step_cap=step_cap, selector="link" if prefer_link else "observe",
                       initial=sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest())
        if inspect:
            ob = steps[0].observation if steps else {}
            row["inspection"] = {
                "roles": [{k: e.get(k) for k in ("role", "name", "busy", "live", "actionable", "text")}
                          for e in ob.get("elements", [])],
                "feedback": ob.get("feedback"), "text": ob.get("text"), "viewport_text": ob.get("viewport_text"),
                "chunks": len(ob.get("research_chunks", [])), "metrics": ob.get("observation_metrics"),
                "failures": [str(s.outcome.get("error", ""))[:90] for s in steps],
                "failure": job.execution_state.get("failure", {}).get("category"),
                "steps": [s.status for s in steps], "objective": job.execution_state.get("objective_outcome", {}).get("outcome"),
            }
        return row


def discover(client, site):
    page = client.get(SKILLS, params={"website_id": site["id"]})
    page.raise_for_status()
    return page.json()["items"]


def review(client, version, action):
    return post(client, f"{SKILLS}/{version['id']}/review", action=action, digest=version["digest"],
                revision=version["revision"], **({"acknowledge_recovery": True} if action != "retire" else {}))


async def evaluate(client, cohorts, mode, output):
    if mode in {"contrast", "capacity"}:
        return await contrast(client, cohorts, output, capacity=mode == "capacity")
    async with loopback() as web:
        for i, cohort in enumerate(cohorts):
            site = register(client, web)
            activation = "pending"

            async def run(record, phase, **kwargs):
                row = await attempt(client, web, site, cohort, record, phase, inspect=mode == "inspect", **kwargs)
                versions = discover(client, site)
                row.update(cohort=i, candidates=len(versions), activation=activation,
                           registry=[(v["state"], v["uses"]) for v in versions])
                output(row)

            for index, record in enumerate(cohort["teachers"]):
                await run(record, "teacher-" + str(index))
                if mode == "inspect":
                    break
            versions = discover(client, site)
            for record in cohort["targets"]:
                if mode == "tokens":
                    for cap in (2000, 3000, 12000):
                        await run(record, "candidate", tokens=cap)
                    continue
                if mode == "inspect":
                    await run(record, "tight", limit=2)
                    if cohort["control"] == "link":
                        await run(record, "fallback", case="redirect")
                    return
                for policy in ("worker", "direct", "broad"):
                    await run(record, "candidate", policy=policy)
                    await run(record, "candidate", policy=policy, limit=2)
                    if cohort["control"] == "link":
                        await run(record, "candidate", policy=policy, case="redirect")
            if mode == "baseline":
                continue
            # Never use trial targets as teachers. Preserve every arm even when
            # historical acquisition fails to produce a reviewable candidate.
            active = (review(client, versions[0], "approve")
                      if len(versions) == 1 and versions[0]["compatible"] and versions[0]["state"] == "candidate" else None)
            activation = "active" if active else "unavailable"
            for record in cohort["targets"]:
                if mode == "tokens":
                    for cap in (2000, 3000, 12000):
                        await run(record, "approved", tokens=cap)
                        await run(record, "approved", tokens=cap, memory=False)
                    for case in ("bad_citation", "stalled"):
                        await run(record, "approved", tokens=2000, case=case)
                    continue
                await run(record, "approved")
                await run(record, "approved", limit=2)
                await run(record, "approved", limit=2, memory=False)
                for case in ("stalled", "changed", "bad_citation"):
                    await run(record, "approved", case=case)
                if cohort["control"] == "link":
                    await run(record, "approved", case="redirect")
            if active:
                review(client, active, "retire")
                activation = "retired"
            if mode == "tokens":
                continue
            for record in cohort["targets"]:
                await run(record, "retired", limit=2)


async def contrast(client, cohorts, output, *, capacity):
    """Separate preregistered sensitivity panel. Only the historical origin and prior behavior differ."""
    panel = dict(cohorts[0], signal="Reference window", busy=False, control="link", redirect="Reference window")
    targets = [c["targets"][0] for c in cohorts[:2]]

    async with loopback() as automatic, loopback() as linked:
        origins = []
        for key, web in (("automatic", automatic), ("linked", linked)):
            port = urlsplit(web["base"]).port
            with patch.object(settings(), "fixture_port", port):
                origins.append((key, web, register(client, web), port))

        async def run(origin, record, phase, condition, *, cap=2, allowance=12, policy="worker"):
            key, web, site, port = origin
            content = dict(panel, redirect="Reference updated") if condition == "changed" else panel
            case = {"automatic": "fresh", "missing": "stalled"}.get(condition, "redirect")
            with patch.object(settings(), "fixture_port", port):
                row = await attempt(client, web, site, content, record, phase, case=case, step_cap=cap, paired=True,
                                    policy=policy, prefer_link=phase != "teacher", limit=allowance)
                versions = discover(client, site)
            row.update(cohort=key, condition=condition, candidates=len(versions),
                       registry=[(v["state"], v["uses"]) for v in versions])
            output(row)

        for origin in origins:
            for record in panel["teachers"]:
                await run(origin, record, "teacher", origin[0])
        for phase in ("candidate", "approved"):
            if phase == "approved":
                _, _, site, port = origins[0]
                with patch.object(settings(), "fixture_port", port):
                    item, = discover(client, site)
                    review(client, item, "approve")
            budgets = ((2, 2), (3, 3), (20, 12)) if capacity else ((2, 12), (3, 12))
            for cap, allowance in budgets:
                for origin in origins:
                    for record in targets:
                        for policy in (("worker", "broad") if phase == "candidate" else ("worker",)):
                            await run(origin, record, phase, origin[0], cap=cap, allowance=allowance, policy=policy)
                for condition in ("drift", "changed", "missing"):
                    await run(origins[0], targets[0], phase, condition, cap=cap, allowance=allowance)
