"""Exercise a real local claim, browser observation and durable save before another planning pass."""
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright

from app.agent.controller import Controller
from app.agent.planning import initial_plan, specification
from app.agent.policy_memory import preflight
from app.agent.runner import AgentRunner
from app.config import settings
from app.jobs import claim
from app.security import PolicyError
from test_agent import new_task

DOC = """<!doctype html><title>Garden guide</title><main>
<form id="flowering" method="get" action="/guide" role="search">
<label>Search publications<input name="genus" type="search"></label>
</form>
<button form="flowering" formaction="/annual">Annual index</button>
</main>"""
GOAL = "Find the flowering plant directory."
RULE = "Do not send search queries."


async def no_screenshot(_):
    return None


async def test_interrupted_after_observation(client, target, monkeypatch):
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider", "local")
    monkeypatch.setattr(cfg, "ai_model", "mock-review")
    site = target["base_url"]
    task = new_task(client, target, GOAL, mode="autonomous", max_steps=6, memory_enabled=False,
                    allow_search_input=True, success_criteria=[RULE])
    observed = []

    async def intercept(route):
        observed.append(route.request.url)
        if route.request.url == site:
            await route.fulfill(content_type="text/html", body=DOC)
        else:
            await route.abort()

    async with async_playwright() as engine:
        browser = await engine.chromium.launch()
        try:
            ctx = await browser.new_context(service_workers="block")
            await ctx.route("**/*", intercept)
            page = await ctx.new_page()
            await page.goto(site)
            query, regular = await page.locator("button").evaluate("""button => {
                const u = new URL(button.formAction);
                const params = new URLSearchParams(new FormData(button.form, button));
                if (params.size !== 1) throw Error("Expected a single named field");
                params.set(params.keys().next().value, "dahlia");
                u.search = params;
                return [u.href, button.formAction + "?page=3"];
            }""")
            owner = claim()
            runner = AgentRunner(*owner)
            assert runner.id == task["id"]
            runner.screenshot = no_screenshot
            params = {"mode": "autonomous", "allow_search_input": True}
            stale = specification(GOAL, [], params, runner.snapshot["allowed_domains"])
            runner.memory["planning"] = initial_plan(stale, 6)
            runner.memory["discovery_frontier"] = {u: {"url": u} for u in [query, regular]}
            controller = Controller(runner, ctx, page, runner.memory)
            view = await controller.observe()
            assert view.get("search_query_keys")
            # Persist immediately. The ordinary next-plan preparation never runs.
            await runner.checkpoint(controller)
        finally:
            await browser.close()

    assert observed == [site]
    restored = AgentRunner(*owner)
    assert restored.options["success_criteria"] == [RULE]
    calls = []

    async def record(url):
        calls.append(url)
        return url

    admission = []
    for url in (query, regular):
        try:
            await preflight(restored.memory, url, record)
            admission.append(True)
        except PolicyError:
            admission.append(False)
    assert calls == [u for u, ok in zip((query, regular), admission, strict=True) if ok]
    pending = restored.memory["discovery_frontier"]
    row = {"label": "interrupted", "query_allowed": admission[0], "pagination_allowed": admission[1],
           "query_retained": query in pending, "pagination_retained": regular in pending,
           "requests": len(observed), "restored_claim": restored.id == runner.id}
    with (Path(os.environ["SELECTION_ARCHIVE"]) / "interrupted.json").open("x") as file:
        print(json.dumps(row), file=file)
