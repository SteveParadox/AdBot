"""Observe ordinary form destinations, including associated external submitters, without submission."""
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright

from app.agent.contracts import Decision
from app.agent.observe import Observer
from app.agent.planning import guard, initial_plan, specification
from app.agent.policy_memory import preflight, restrict_search_destinations
from app.security import PolicyError

GOAL = "Find published museum hours."
SITE = "https://atlas.test/"
RULE = "Do not send search queries."
DOC = """<!doctype html><html lang="en"><title>Museum atlas</title><main>
<form id="dates" action="/by-year" method="get" role="search">
<label>Search periods<input type="search" name="period"></label>
<button id="ordinary">Search periods</button>
<button id="special" formaction="/by-season">Season calendar</button>
<button id="post" formaction="/season-note" formmethod="post">Send note</button>
</form>
<form id="areas" method="post" action="/directory" role="search">
<label>Search areas<input type="search" name="area"></label>
<button id="read" formmethod="get">Search directory</button>
<button id="change" formmethod="get" formaction="/districts">Search districts</button>
</form>
<button type="submit" id="outside" form="dates" formaction="/by-month">Search by month</button>
</main></html>"""


async def observe_and_describe():
    requests = []

    async def route(r):
        requests.append(r.request.url)
        if r.request.url == SITE:
            await r.fulfill(content_type="text/html", body=DOC)
        else:
            await r.abort()

    async with async_playwright() as engine:
        browser = await engine.chromium.launch()
        try:
            ctx = await browser.new_context(service_workers="block")
            await ctx.route("**/*", route)
            page = await ctx.new_page()
            await page.goto(SITE)
            obs = await Observer().observe(page, "t1", GOAL)
            buttons = await page.locator("button").evaluate_all("""buttons => buttons.map(b => {
              const form = b.form;
              const method = b.hasAttribute("formmethod") ? b.formMethod : form.method;
              const action = b.hasAttribute("formaction") ? b.formAction : form.action;
              const u = new URL(action);
              const entries = new URLSearchParams(new FormData(form, b));
              if (entries.size !== 1) throw Error("Expected one successful control");
              entries.set(entries.keys().next().value, "spring");
              u.search = entries;
              return [b.id, method, action, u.href];
            })""")
        finally:
            await browser.close()
    assert requests == [SITE]
    observed = {e.get("dom_id"): e.get("form") for e in obs["elements"]}
    for name, method, action, _ in buttons:
        assert observed[name]["method"] == method.upper() and observed[name]["action"] == action
    return obs, buttons


async def test_effective_destinations():
    obs, buttons = await observe_and_describe()
    tasks = [(name, method, query, RULE) for name, method, action, query in buttons]
    tasks.extend([
        ("untagged", "get", SITE + "by-season", RULE),
        ("pages", "get", SITE + "by-month?page=2", RULE),
        ("wrong-field", "get", SITE + "districts?period=spring", RULE),
        ("wrong-external", "get", SITE + "by-month?area=spring", RULE),
        ("permitted", "get", SITE + "by-season?period=spring", None),
        ("independent", "get", SITE + "directory?period=spring", RULE),
    ])
    for label, method, target, criterion in tasks:
        opts = {"mode": "autonomous", "allow_search_input": True, "allow_form_input": True}
        spec = specification(GOAL, [criterion] if criterion else [], opts, ["atlas.test"])
        proposal = Decision(decision="NAVIGATE", url=target, observation="Museum calendar",
                            reason="View calendar", confidence=1, expected_result="Hours")
        memory = {}
        restrict_search_destinations(memory, spec, obs)
        saved = json.loads(json.dumps(memory))
        calls = []

        async def recording_stub(url):
            calls.append(url)
            return url

        try:
            guard(initial_plan(spec, 10), proposal, obs)
            live = True
        except PermissionError:
            live = False
        try:
            await preflight(saved, target, recording_stub)
            restored = True
        except PolicyError:
            restored = False
        assert calls == ([target] if restored else [])
        row = {"label": label, "criterion": criterion, "method": method, "target": target,
               "guard": live, "preflight": restored}
        with (Path(os.environ["SELECTION_ARCHIVE"]) / (label + ".json")).open("x") as file:
            print(json.dumps(row), file=file)
