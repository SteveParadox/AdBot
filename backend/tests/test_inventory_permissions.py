"""Document ownership, grant narrowing and redaction on local synthetic pages."""
import asyncio
import time
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock

from playwright.async_api import async_playwright, Error as BrowserError
import pytest

from app import browser
from app.agent import runner as runtime
from app.agent.controller import Controller
from app.agent.contracts import Decision
from app.agent.planning import initial_plan, specification
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.db import PageVisit, AutomationEvent
from app.config import settings
from app.security import Policy


URL = "https://example.test/products"


def worker(objective="List all voltage regulators.", criteria=()):
    runner = AgentRunner.__new__(AgentRunner)
    runner.policy = Policy(["example.test"])
    runner.gate = asyncio.Event()
    runner.gate.set()
    runner.id, runner.token, runner.snapshot = "test", None, {}
    runner.cfg = {"max_pages": 6, "navigation_timeout_ms": 5000, "respect_robots": False,
                  "wait_selector": "", "scroll": False, "screenshots": False}
    runner.objective = objective
    runner.options = dict(success_criteria=list(criteria), allow_form_input=False, allow_search_input=False, allow_downloads=False,
                          max_tokens=2000, max_steps=5, memory_enabled=False, mode="autonomous")
    runner.mode, runner.research_mode, runner.hints = "autonomous", False, []
    runner.memory = {"evidence": [], "failures": [], "visited_urls": [], "recent_actions": [], "answers": [],
                     "planning": initial_plan(specification(runner.objective, list(criteria), runner.options, ["example.test"]), 5)}
    runner.screenshot = AsyncMock(return_value=None)
    return runner


async def test_redact_navigation_telemetry_without_changing_destination_checks(monkeypatch):
    runner = worker()
    runner.response_for = lambda page: SimpleNamespace(status=200)
    page = SimpleNamespace(
        url=URL+"#token=PRIVATE", title=AsyncMock(return_value="Item "+URL+"?signature=PRIVATE"),
        content=AsyncMock(return_value="Document"), locator=lambda _: SimpleNamespace(evaluate_all=AsyncMock(return_value=[])),
    )
    recorded = []
    job = SimpleNamespace(pages_visited=0)
    session = SimpleNamespace(add=recorded.append, flush=lambda: None)
    monkeypatch.setattr(browser, "transaction", lambda: nullcontext(session))
    monkeypatch.setattr(browser, "owned_job", lambda *_: job)
    runner.permitted = AsyncMock(side_effect=runner.policy.check)
    source = URL + "?access_token=PRIVATE"
    assert not (await runner.visit(page, source, navigate=False))[2]
    runner.permitted.assert_awaited_once_with(source)
    visit, = [r for r in recorded if isinstance(r, PageVisit)]
    events = [r for r in recorded if isinstance(r, AutomationEvent)]
    assert len(events) == 2
    assert "PRIVATE" not in str((visit.requested_url, visit.final_url, visit.page_title, [e.details for e in events]))


@pytest.mark.browser
async def test_screenshot_masks_embedded_and_plain_editable_values(monkeypatch, tmp_path):
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        try:
            page = await b.new_page(service_workers="block", viewport={"width": 440, "height": 220})
            monkeypatch.setattr(settings(), "artifact_dir", tmp_path)
            runner = worker()

            async def capture(public, private):
                await page.set_content(f"""
                    <main>{public}</main>
                    <p contenteditable>{private}</p>
                    <p contenteditable="plaintext-only">{private}</p>
                    <iframe srcdoc='<textarea>{private}</textarea>'></iframe>
                """)
                return (tmp_path / await browser.Runner.screenshot(runner, page)).read_bytes()

            assert await capture("Public", "AAA") == await capture("Public", "BBB")
            assert await capture("Public", "AAA") != await capture("Changed", "AAA")
        finally:
            await b.close()


@pytest.mark.browser
async def test_non_document_response_cannot_rehabilitate_denied_page():
    async def dispatch(route):
        path = route.request.url.removeprefix(URL)
        if path in {"/allowed", "/denied"}:
            return await route.fulfill(status=403 if path == "/denied" else 200,
                                       content_type="text/html", body="<main>Observed inventory</main>")
        if path in {"/empty", "/reset"}:
            return await route.fulfill(status=204 if path == "/empty" else 205)
        return await route.fulfill(status=200, content_type="application/octet-stream",
                                   headers={"Content-Disposition": "attachment"}, body=b"test")

    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        try:
            page = await b.new_page(accept_downloads=False, service_workers="block")
            runner = worker()
            controller = runner.controller = Controller(runner, page.context, page, runner.memory)
            await page.route("**/*", dispatch)
            for path in ("empty", "reset", "download"):
                await page.goto(URL + "/denied")
                await page.evaluate("() => history.replaceState({},'', '/products/allowed')")
                try:
                    await page.goto(URL + "/" + path, timeout=3000)
                except BrowserError:
                    pass
                view = await controller.observe(directory="semantic:voltage regulators")
                assert view["http_status"] == 403
            await page.goto(URL + "/allowed", wait_until="load")
            assert (await controller.observe(research=True))["http_status"] == 200
        finally:
            await b.close()


@pytest.mark.browser
@pytest.mark.parametrize(("objective", "route_name", "criteria"), [
    ("List all voltage regulators.", "directory_collection", []),
    ("List all voltage regulators in Denmark.", "general", []),
    ("List all voltage regulators with name and price.", "general", []),
    ("List all voltage regulators excluding manual models.", "general", []),
    ("List voltage regulators in Denmark.", "enumeration", []),
    ("List all voltage regulators.", "general", ["Include product prices."]),
    ("List all voltage regulators.", "general", ["Do not change any site data."]),
])
async def test_model_fallback_on_read_only_inventory_never_arms_a_mutation(monkeypatch, objective, route_name, criteria):
    class Stop(BaseException):
        pass

    async def local_db(function, *args):
        if function.__name__ == "read_start":
            return 0
        if function.__name__ == "record_observation":
            return 1
        if function.__name__ in {"record_failure", "record_exception"}:
            raise AssertionError("The unambiguous read-only control must remain usable")

    async def choose(kind, payload, schema, observation=None, **kwargs):
        button = next(row for row in observation["elements"] if row["role"] == "button")
        return Decision(decision="CLICK", target={"element_id": button["element_id"]}, confidence=1,
                        reason="Read the displayed list", expected_result="List", observation="Observed button")

    monkeypatch.setattr(runtime, "database_call", local_db)
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        try:
            page = await b.new_page(service_workers="block")
            await page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html",
                             body="<main><h1>Showroom</h1><button>View inventory</button></main>")
                             if route.request.url == URL else route.abort())
            await page.goto(URL)
            runner = worker(objective, criteria)
            runner.deadline = time.time() + 60
            runner.restore_tabs = AsyncMock()
            runner.prepare_plan = AsyncMock()
            runner.checkpoint = AsyncMock()
            runner.context_memory = lambda *args: {}
            runner.ask_model = choose
            controller = runner.controller = Controller(runner, page.context, page, runner.memory)

            async def before_click(*args, **kwargs):
                assert controller.mutation is None
                assert kwargs["require_content"]
                raise Stop

            controller.engine.perform = before_click
            route = select_route(runner.objective, runner.options)
            assert route.name == route_name
            with pytest.raises(Stop):
                await runner.execute_routed_steps(controller, route, False)
        finally:
            await b.close()
