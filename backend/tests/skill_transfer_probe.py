"""Developer-authored controlled ablation, shared by CLI and browser regression.

The simulated model sees only runner-supplied observations. The independent
grader holds literal expected rows, source scope and action budgets.
"""
from html import escape
import json
import time
from unittest.mock import patch

from playwright.async_api import async_playwright
from sqlalchemy import select

from app.agent.claim_review import publishable
from app.agent.model import ModelCallBudgetExceeded, ModelClient
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, Job, Session
from app.jobs import claim
from app.worker import execute

SKILLS = "/api/skills/v1"
CASES = (
    ("Tag", "Function", "Centrifuges", "Pumps",
     (("Lab A", "Separates samples using centrifugation"), ("Lab B", "Spins a mixture to isolate particles")),
     (("E31", "Circulates water in a tank"), ("E44", "Pumps oil into a vessel"), ("E60", "Moves water across a dam"))),
    ("Code", "Eligibility", "Weekend courses", "Fellowships",
     (("KH", "Open to local adult learners"), ("MB", "Accepts international visiting students")),
     (("HT", "Open to graduate researchers"), ("QS", "Accepts final year medical students"))),
    ("Route", "Coverage", "Sailings", "Rail services",
     (("CT", "The eastern islands and the capital"), ("KM", "Coastal villages served on weekdays")),
     (("012", "All stations in the northern counties"), ("022", "All stations in the northern counties"))),
    ("SKU", "Capability", "Audio editors", "Photo editors",
     (("Band", "Reduces noise on recorded voices"), ("Solo", "Splits audio clips by length")),
     (("Lens", "Corrects distortion in photographs"), ("Light", "Repairs highlights in raw photos"))),
)


def markup(heading, columns, records):
    head = "".join(f"<th>{escape(label)}</th>" for label in columns)
    rows = "".join("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in record) + "</tr>" for record in records)
    return f"<main><h1>{escape(heading)}</h1><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></main>"


def post(client, endpoint, **payload):
    result = client.post(endpoint, json=payload)
    if not 200 <= result.status_code < 300:
        raise RuntimeError(f"Unexpected local API status {result.status_code} for {endpoint.split('/')[2]}")
    return result.json()


async def attempt(client, browser, site, mode, heading, columns, records):
    objective = f"List {heading} with " + " and ".join(columns)
    html = markup(heading, columns, records)
    calls, refused, loads, sizes = [], [], [], []
    quota = 2 if mode.startswith("limited_") else None

    async def isolated(runner):
        # No proxy, service, fixture listener or DNS. All requests are locally
        # fulfilled on an isolated Chromium page or aborted.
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

    async def answer(self, kind, payload, schema, *args, **kwargs):
        if quota is not None and len(calls) >= quota:
            refused.append(kind)
            raise ModelCallBudgetExceeded("Simulated provider request allowance exhausted")
        calls.append(kind)
        sizes.append(len(json.dumps(payload, ensure_ascii=False, default=str).encode()))
        if kind == "plan":
            return schema.model_validate(payload["seed_plan"])
        if kind == "route":
            return schema(exhaustive_inventory=False, entity_phrase="")
        if kind == "classify":
            return schema(records=[{"id": r["id"], "classification": "match", "evidence": 1}
                                   for r in payload["records"]])
        if kind == "verify":
            ids = [item["id"] for item in payload["evidence"] if item["id"].startswith("capture-")]
            return schema(complete=True, explanation="Checked the observed table", checks=[
                {"criterion": criterion, "met": True, "evidence_ids": ["absent"] if mode == "bad_citation" else ids}
                for criterion in payload["success_criteria"]])
        if kind != "decide":
            raise AssertionError("Unexpected simulated model purpose")
        group = next(group for group in payload["current_page"]["record_groups"] if group["kind"] == "row")
        columns_seen = [cell["label"] for cell in group["examples"][0]]
        index = min(range(len(columns_seen)), key=lambda i: len(group["examples"][0][i]["value"]))
        return schema(observation="A labeled table is visible", reason="Map each column to its observed label",
                      confidence=.95, expected_result="Candidate rows", decision="CAPTURE_RECORDS",
                      capture={"group": group["id"], "identity": index + 1, "restrict_to_objective": True,
                               "fields": [{"name": name, "position": i} for i, name in enumerate(columns_seen, 1)]})

    started = time.perf_counter()
    identifier = post(client, "/api/agent/tasks", website_id=site["id"], objective=objective, max_steps=4,
                      mode="autonomous", memory_enabled=not mode.endswith("memory_off"))["id"]
    with patch.object(AgentRunner, "run", isolated), patch.object(ModelClient, "request", answer):
        lease = claim()
        if not lease or lease[0] != identifier:
            raise RuntimeError("A disposable, idle database is required")
        await execute(*lease)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    with Session() as session:
        job = session.get(Job, identifier)
        task = session.get(AgentTask, identifier)
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier).order_by(AgentStep.number)).all()
        captures = [s for s in steps if s.decision.get("decision") == "CAPTURE_RECORDS"]
        result = task.result or {}
        actual = result.get("structured_records", [])
        required = [dict(zip(columns, row)) for row in records]
        values = [row["fields"] for row in actual]
        evidence = {item["id"]: item for item in result.get("evidence", [])}
        supported = sum(row["source_url"] == site["base_url"] and
                        evidence.get(f"capture-{row['step_id']}", {}).get("url") == site["base_url"] and
                        " | ".join(row["fields"][name] for name in columns) in
                        evidence[f"capture-{row['step_id']}"]["quote"].splitlines() for row in actual)
        checks = result.get("verification", {}).get("checks", [])
        valid = (mode != "bad_citation" and values == required and supported == len(required)
                 and all(c.get("met") is True and c["evidence_ids"] and set(c["evidence_ids"]) <= evidence.keys()
                         for c in checks) and any(c.get("criterion") == objective for c in checks)
                 and publishable(result, task.memory, require_receipt=True))
        verified = job.status == "completed" and valid
        return {"mode": mode, "objective": objective, "terminal": job.status, "verified": verified,
                "false_success": job.status == "completed" and not valid, "rows": len(values),
                "expected_rows": len(required), "correct_rows": sum(row in required for row in values),
                "supported_rows": supported, "expected_fields": len(required) * len(columns),
                "correct_fields": sum(actual.get(key) == value for actual, expected in zip(values, required)
                                      for key, value in expected.items()),
                "duplicates": len(values) - len({tuple(sorted(row.items())) for row in values}),
                "steps": len(steps), "document_loads": len(loads), "calls": calls,
                "request_allowance": quota, "refused": refused,
                "model_input_json_bytes": sum(sizes), "elapsed_ms": elapsed_ms,
                "capture_origins": [step.outcome.get("decision_origin") for step in captures],
                "skill_report": bool(result.get("skill_report"))}


async def evaluate(client, *, cases=CASES, repeats=1):
    cfg = settings()
    attempts = []
    with (patch.object(cfg, "ai_provider", "local"), patch.object(cfg, "memory_enabled", True),
          patch.object(cfg, "fixture_mode", True), patch.object(cfg, "fixture_port", 58031)):
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                for trial in range(repeats):
                    for key, attribute, source, target, train, test in cases:
                        site = post(client, "/api/websites", name="Local table fixture",
                                    allowed_domains=["127.0.0.1"], base_url="http://127.0.0.1:58031/fixture",
                                    authorized=True, configuration={"respect_robots": False, "delay_seconds": .1,
                                    "max_duration_seconds": 60, "screenshots": False})

                        async def run(mode):
                            result = await attempt(
                                client, browser, site, mode, source if mode == "training" else target,
                                (key, attribute) if mode == "training" else (attribute, key),
                                train if mode == "training" else tuple((b, a) for a, b in test))
                            attempts.append({**result, "trial": trial + 1})

                        await run("training")
                        items = client.get(SKILLS, params={"website_id": site["id"]}).json()["items"]
                        if len(items) != 1:
                            raise AssertionError(("Expected one skill from a verified trace", attempts[-1]))
                        candidate = items[0]
                        for mode in ("memory_off", "candidate", "limited_memory_off", "limited_candidate"):
                            await run(mode)
                        path = f"{SKILLS}/{candidate['id']}/review"
                        active = post(client, path, action="approve", digest=candidate["digest"],
                                      revision=candidate["revision"],
                                      **({"acknowledge_mapping": True} if candidate.get("mapping") else {}))
                        await run("approved")
                        await run("limited_approved")
                        await run("bad_citation")
                        post(client, path, action="retire", digest=active["digest"], revision=active["revision"])
                        await run("retired")
                        await run("limited_retired")
            finally:
                await browser.close()
    return attempts
