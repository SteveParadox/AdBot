"""Capture two independent admission checks for a form-derived destination. No dispatched actions."""
import json
import os
from pathlib import Path
from urllib.parse import urljoin

from playwright.async_api import async_playwright

from app.agent.contracts import Decision
from app.agent.observe import Observer
from app.agent.planning import guard, initial_plan, specification
from app.agent.policy_memory import preflight, restrict_search_destinations
from app.security import PolicyError

START = "https://crossings.test/"
GOAL = "Find the river crossings inventory."
DOC = """<!doctype html><title>River atlas</title>
<main><h1>River crossings</h1>
<form action="/maps/inventory" method="get" role="search">
<label>Search<input type="search" id="probe" name="basin"></label>
</form></main>"""
OPTS = {"mode": "autonomous", "allow_search_input": True, "allow_form_input": True}
SUBMIT = "Do not send search queries."
ACCESS = "Never open the site search."


async def inspect():
    requests = []

    async def route(req):
        requests.append(req.request.url)
        if req.request.url == START:
            await req.fulfill(content_type="text/html", body=DOC)
        else:
            await req.abort()

    async with async_playwright() as engine:
        browser = await engine.chromium.launch()
        try:
            ctx = await browser.new_context(service_workers="block")
            await ctx.route("**/*", route)
            tab = await ctx.new_page()
            await tab.goto(START)
            observation = await Observer().observe(tab, "t1", GOAL)
            # Reconstruct the GET URL from successful controls. No submit() and no request.
            action, query = await tab.locator("form").evaluate("""form => {
                const params = new URLSearchParams(new FormData(form));
                const field = form.querySelector('input');
                if (!params.has(field.name)) throw Error('Missing field name');
                params.set(field.name, 'river crossings');
                const dest = new URL(form.action);
                dest.search = params;
                return [form.action, dest.href];
            }""")
        finally:
            await browser.close()
    assert requests == [START]
    return observation, action, query


async def test_observed_query_navigation():
    observation, action, query = await inspect()
    field, = [e for e in observation["elements"] if e.get("type") == "search"]
    assert field["form"]["action"] == action and field["form"]["method"] == "GET"
    assert not any(e.get("href") for e in observation["elements"])
    rows = [
        ("dispatch", SUBMIT, query),
        ("tab", SUBMIT, query),
        ("page", SUBMIT, query + "&page=2"),
        ("prefix", SUBMIT, query.replace("?", "?page=2&")),
        ("encoded", SUBMIT, query.replace("basin", "b%61sin")),
        ("access", ACCESS, query),
        ("access-base", ACCESS, action),
        ("submit-base", SUBMIT, action),
        ("submit-browse", SUBMIT, action + "?page=2"),
        ("other", SUBMIT, urljoin(START, "maps/archive?basin=North")),
        ("permission", None, query),
        ("fragment", SUBMIT, action + "#basin=north"),
    ]
    for label, instruction, target in rows:
        spec = specification(GOAL, [instruction] if instruction else [], OPTS, ["crossings.test"])
        kind = "OPEN_TAB" if label == "tab" else "NAVIGATE"
        decision = Decision(decision=kind, observation="River atlas", url=target,
                            reason="Review available crossings", confidence=1, expected_result="Crossings")
        memory = {}
        restrict_search_destinations(memory, spec, observation)
        restored = json.loads(json.dumps(memory))
        reached = []

        async def transport(url):
            reached.append(url)
            return url

        try:
            guard(initial_plan(spec, 10), decision, observation)
            live = True
        except PermissionError:
            live = False
        try:
            await preflight(restored, target, transport)
            saved = True
        except PolicyError:
            saved = False
        assert reached == ([target] if saved else [])
        row = {"label": label, "criterion": instruction, "action": kind, "target": target,
               "field": {k: field.get(k) for k in ("name", "role", "type", "search_interface", "form")},
               "has_parameter": "basin" in json.dumps(field), "guard": live, "preflight": saved}
        with (Path(os.environ["SELECTION_ARCHIVE"]) / (label + ".json")).open("x") as file:
            print(json.dumps(row), file=file)
