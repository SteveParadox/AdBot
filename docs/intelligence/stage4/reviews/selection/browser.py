"""Review experiment using an offline browser with an in-memory page and no site listener."""
from dataclasses import asdict
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright
import pytest
from sqlalchemy import select

from app.agent.controller import Controller
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, transaction
from app.jobs import claim
from test_agent import new_task
from review_selection_cases import CATALOG, SITE, TRIALS

BROWSER_CASES = {"direct", "explicit-no-scope", "explicit-no-search", "queries", "owned-control",
                 "entry", "nonsearch-text", "allow-search-only"}

DOCUMENT = """<!doctype html>
<html lang="en"><head><title>Crossing map</title></head>
<body><main><h1>Map of River Crossings</h1>
<div role="search"><label>Search<input type="search" id="term"></label>
<p id="matches">Type to filter</p></div>
<a href="/crossings/inventory">River crossings inventory</a></main>
<script>
window.events = [];
document.querySelector('input').addEventListener('input', e => {
  window.events.push(e.target.value);
  document.querySelector('#matches').innerText = 'Map results for ' + e.target.value;
});
</script></body></html>"""


class Stop(Exception):
    pass


@pytest.mark.browser
@pytest.mark.parametrize("trial", [t for t in TRIALS if t.label in BROWSER_CASES], ids=lambda t: t.label)
async def test_actual_choice(client, target, monkeypatch, trial):
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider", "local")
    monkeypatch.setattr(cfg, "ai_model", "mock-review")
    task = new_task(client, target, trial.objective, mode="autonomous", max_steps=6, memory_enabled=False,
                    allow_search_input=trial.scope, success_criteria=[trial.criteria or trial.objective])
    runner = AgentRunner(*claim())
    assert runner.id == task["id"]
    route = select_route(trial.objective, runner.options)
    runner.memory["execution_route"] = asdict(route)
    assert route.name == "general"
    runner.research_mode = False
    async with async_playwright() as engine:
        browser = await engine.chromium.launch()
        try:
            context = await browser.new_context(service_workers="block")
            page = await context.new_page()
            observed = []

            async def intercept(req):
                observed.append([req.request.method, req.request.url])
                if req.request.url == SITE and req.request.method == "GET":
                    await req.fulfill(body=DOCUMENT, content_type="text/html")
                else:
                    await req.abort()

            await context.route("**/*", intercept)
            controller = Controller(runner, context, page, runner.memory)
            original = controller.act

            async def act(decision, *args, **kwargs):
                if decision.decision == "NAVIGATE":
                    assert decision.url == CATALOG
                    raise Stop("catalog")
                assert decision.decision == "SEARCH"
                assert kwargs["read_only"] is True
                await original(decision, *args, **kwargs)
                raise Stop("query")

            async def permitted(url):
                return runner.policy.check(url)

            async def no_screenshot(_):
                return None

            async def load(url):
                assert url == SITE
                await page.goto(url)
                controller.tabs["t1"]["history"] = [url]

            async def no_model(*args, **kwargs):
                raise AssertionError("unexpected model request")

            controller.act, controller.navigate = act, load
            runner.permitted, runner.screenshot, runner.ask_model = permitted, no_screenshot, no_model
            with pytest.raises(Stop) as captured:
                await runner.execute_routed_steps(controller, route, False)
            assert observed == [["GET", SITE]]
            user_input = await page.evaluate("events")
            with transaction() as session:
                memory = session.get(AgentTask, task["id"]).memory
                step = session.scalar(select(AgentStep).where(AgentStep.job_id == runner.id).order_by(AgentStep.number))
                result = {"label": trial.label, "first_decision": step.decision["decision"],
                          "action": captured.value.args[0], "scope": trial.scope,
                          "read_search": memory["planning"]["specification"]["permissions"].get("read_search"),
                          "input_events": user_input, "interceptions": observed, "browser": browser.version}
            out = Path(os.environ["SELECTION_ARCHIVE"]) / f"{trial.label}.json"
            with out.open("x") as f:
                print(json.dumps(result, sort_keys=True), file=f)
        finally:
            await browser.close()
