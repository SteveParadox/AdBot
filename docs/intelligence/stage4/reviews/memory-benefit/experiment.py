"""Run from the repository root. The independent offline grader is a separate program."""
import argparse
import asyncio
import json
import random
import resource
import sys
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.async_api import async_playwright
from sqlalchemy import select

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from consumer import simulator  # noqa: E402
from fixtures import question, site_pages  # noqa: E402
from harness import application, post, task, transport, website  # noqa: E402


def debug(payload):
    page = payload.get("current_page", {})
    print(payload["purpose"], [e.get("name") for e in page.get("elements", [])],
          [(e.get("name"), e.get("href"), e.get("actionable")) for e in page.get("elements", [])],
          [e["content"] for e in payload.get("historical_hints", [])],
          [(e.get("quote"), e.get("source_title")) for e in payload.get("excerpts", payload.get("evidence", []))],
          flush=True)


def summarize(identifier, origin, objective):
    from app.agent.claim_review import publishable
    from app.agent.review_protocol import provenance
    from app.document_status import usable_document
    from app.config import settings
    from app.db import AgentStep, AgentTask, Job, MemoryEntry, Session

    with Session() as session:
        job, saved = session.get(Job, identifier), session.get(AgentTask, identifier)
        observations = session.scalars(select(AgentStep).where(AgentStep.job_id == identifier)
                                       .order_by(AgentStep.number)).all()
        entries = session.scalars(select(MemoryEntry).where(MemoryEntry.source_job_id == identifier)).all()
        result = saved.result or {}
        verification = result.get("verification", {})
        step_ids = {s.id: s.number for s in observations}
        ids = {e["id"]: i for i, e in enumerate(result.get("evidence", []), 1)}
        missing = set()

        def references(item):
            refs = item.get("evidence_ids", [])
            missing.update(set(refs) - ids.keys())
            return [ids.get(ref, -1) for ref in refs]

        def matches(e, *, after=False):
            # Preserve both boundaries. Navigation attributes an excerpt to
            # the step that produced the post-action observation.
            found = []
            for step in observations:
                obs = step.outcome.get("evidence_observation", {}) if after else step.observation
                if step.status != "succeeded" or not obs or not usable_document(obs.get("http_status")):
                    continue
                if any(provenance(e) == provenance({**chunk, "url": obs.get("url"), "step_id": e.get("step_id"),
                                                    "source_title": obs.get("title"),
                                                    "extraction_method": chunk.get("method", "rendered_dom")})
                       for chunk in obs.get("research_chunks", [])):
                    found.append(step.number)
            return found

        steps = [{"step": s.number, "path": urlsplit(s.observation["url"]).path,
                  "title": s.observation.get("title"), "decision": s.decision.get("decision"),
                  "origin": s.outcome.get("decision_origin")} for s in observations]
        evidence = [{"ref": ids[e["id"]], "text": e.get("quote"), "title": e.get("source_title"),
                     "step": step_ids.get(e.get("step_id")), "path": urlsplit(e.get("url", "")).path,
                     "local": e.get("url", "").startswith(origin + "/"),
                     "matches": matches(e), "after_matches": matches(e, after=True),
                     "verified": e.get("verification_status") == "verified"} for e in result.get("evidence", [])]
        claims = [{"text": c["text"], "refs": references(c)} for c in result.get("claims", [])]
        checks = [{"criterion": c.get("criterion"), "met": c.get("met"), "refs": references(c)}
                  for c in verification.get("checks", [])]
        budget = saved.memory["adaptive_budget"]
        out = {"objective": objective, "status": job.status,
               "outcome": job.execution_state.get("objective_outcome", {}).get("outcome"),
               "receipt": bool(result and publishable(result, saved.memory, require_receipt=True)),
               "complete": verification.get("complete"), "steps": steps, "evidence": evidence, "claims": claims,
               "checks": checks, "intact": not missing and len(ids) == len(evidence),
               "calls": saved.model_calls, "input_tokens_proxy": saved.prompt_tokens,
               "output_tokens_proxy": saved.completion_tokens,
               "context": settings().memory_context_tokens, "budget": {k: budget[k] for k in ("tier", "max_tokens", "max_steps", "max_model_calls")},
               "stored": sorted((e.kind, e.content) for e in entries)}
        return out, [e.id for e in entries]


async def run_task(client, browser, site, origin, objective, pages, steps, *, headers=None,
                   ignore=False, remember=True, trace=False):
    from app.agent.runner import AgentRunner
    from app.jobs import claim
    from app.worker import execute

    calls, loads, blocked = [], [], []

    async def isolated(runner):
        context = await browser.new_context(service_workers="block", **runner.context_options())
        page = await context.new_page()
        runner.crawl_delay = 0

        async def local(route):
            url = route.request.url
            path = urlsplit(url).path
            if path not in pages or url != origin + path or route.request.method != "GET":
                blocked.append(route.request.method)
                await route.abort()
                return
            loads.append(path)
            await route.fulfill(body=pages[path], content_type="text/html")

        try:
            await context.route("**/*", local)
            await page.route("**/*", local)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            await runner.execute_page(page, context)
        finally:
            await context.close()

    receive = simulator(calls, ignore, debug if trace else None)
    started, cpu = time.perf_counter(), time.process_time()
    identifier = task(client, site, objective, steps=steps, headers=headers, remember=remember)
    with (patch.object(AgentRunner, "run", isolated), patch("app.agent.model.model_clients", transport(receive))):
        lease = claim()
        assert lease and lease[0] == identifier
        await execute(*lease)
    elapsed = round(1000 * (time.perf_counter() - started), 3)
    cpu_ms = round(1000 * (time.process_time() - cpu), 3)
    out, identifiers = summarize(identifier, origin, objective)
    out.update(elapsed_ms=elapsed, cpu_ms=cpu_ms, loads=loads, blocked=blocked, requests=calls)
    if trace:
        print(json.dumps(out, ensure_ascii=False), flush=True)
    return out, identifiers


async def treatment(client, origin, other, browser, case, arm, steps, trace):
    from app.config import settings

    settings().memory_context_tokens = 1800 if arm == "wide" else 600
    site = website(client, origin, path=f"/leaf/{case['slot']}" if arm == "direct" else "/desk")
    prior_site = website(client, origin, other) if arm == "foreign" else site
    if arm == "other_site":
        prior_site = website(client, origin)
    stale = arm in {"stale", "instruction"}
    if arm not in {"fresh", "direct"}:
        prior, entries = await run_task(client, browser, prior_site, origin, question(case, previous=True),
                                        site_pages(case, previous=True, stale=stale, literal=arm == "literal"), 1,
                                        headers=other if arm == "foreign" else None, trace=trace)
        if arm == "erased":
            if entries:
                record = post(client, "/api/memory/v1/delete?namespace=" + site["id"], ids=entries)
                prior["removed"] = record["deleted"]
                assert all(client.get("/api/memory/v1/memories/" + key, params={"namespace": site["id"]})
                           .status_code == 404 for key in entries)
        if arm == "foreign":
            prior["foreign_status"] = client.get("/api/memory/v1/memories",
                                                 params={"namespace": prior_site["id"]}).status_code
        yield {"phase": "seed", **prior}
    for i in range(2 if arm in {"on", "off", "wide"} else 1):
        result, _ = await run_task(client, browser, site, origin, question(case, instruction=arm == "instruction"),
                                   site_pages(case, revision=bool(i)), steps, ignore=arm == "blind",
                                   remember=arm != "off", trace=trace)
        yield {"phase": "revision" if i else "target", **result}


async def evaluate(argv):
    cases = json.loads((HERE / ("pilot.json" if argv.pilot else "heldout.json")).read_text())
    design = json.loads((HERE / "design.json").read_text())
    output = argv.output
    with application() as (client, origin, other), output.open("x") as stream:
        from app.config import settings

        cfg = settings()
        cfg.ai_ollama_native = True
        cfg.ai_ollama_context_tokens = 16384
        cfg.ai_max_output_tokens = 1024
        cfg.ai_model = "simulated"
        plan = [(case, arm, int(steps)) for case in cases for steps, arms in design["arms"].items()
                for arm in arms if not argv.pilot or arm in argv.pilot.split(",")]
        random.Random(design["shuffle"]).shuffle(plan)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            try:
                print("Chromium", browser.version, "paired groups", len(plan), flush=True)
                for index, (case, arm, steps) in enumerate(plan):
                    async for row in treatment(client, origin, other, browser, case, arm, steps, bool(argv.pilot)):
                        result = {"id": case["id"], "arm": arm, "limit": steps, **row}
                        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")), file=stream, flush=True)
                    print(index + 1, case["id"], arm, steps, flush=True)
            finally:
                await browser.close()
    print("Python peak RSS KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", help="comma-separated arms on the discarded pilot only")
    asyncio.run(evaluate(parser.parse_args()))
