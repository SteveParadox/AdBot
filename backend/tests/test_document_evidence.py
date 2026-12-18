"""A reference to a rendered page is not evidence of a complete response."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import async_playwright

from app.agent.contracts import Decision
from app.agent.controller import Controller
from app.agent.directory import DirectoryCollection
from app.agent.effect_policy import confirmation_digest
from app.agent.progress import assess_page
from app.agent.research import capture_evidence
from app.agent.runner import AgentRunner
from app.db import AgentStep, transaction
from app.jobs import claim

URL = "https://example.test/details"
QUOTE = "North Shore opens every Monday."


@pytest.mark.parametrize("channel", ["text", "viewport_text", "research_chunks"])
async def test_current_or_historical_partial_source_is_rejected_until_reobserved(client, target, monkeypatch, channel):
    from app.config import settings

    monkeypatch.setattr(settings(), "ai_provider", "local")
    response = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": "Find service hours"})
    runner = AgentRunner(*claim())
    assert runner.id == response.json()["id"]
    value = QUOTE if channel != "research_chunks" else [{"quote": QUOTE}]
    page = {"url": target["base_url"], "http_status": 206, channel: value}
    with transaction() as session:
        session.add(AgentStep(job_id=runner.id, number=1, observation=page))
    decision = Decision(decision="EXTRACT", observation="Opening hours", reason="Collect hours", confidence=1,
                        expected_result="Source-backed hours", text=QUOTE, source_quote=QUOTE)
    for observed in (page, {"url": target["base_url"]}):
        with pytest.raises(ValueError, match="not found"):
            await runner.extract(decision, observed, 101)
    assert not runner.memory["evidence"]
    item = await runner.extract(decision, {**page, "http_status": 200}, 102)
    assert item["quote"] == QUOTE and item["step_id"] == 102


@pytest.mark.parametrize("status", [101, 202, 204, 205, 206, 302, 403, 500, True, "200"])
def test_unusable_document_cannot_supply_facts_receipts_or_catalog_coverage(status):
    observed = {"url": URL, "http_status": status, "text": "Record added.",
                "research_chunks": [{"heading": "North Shore", "quote": QUOTE, "entities": ["North Shore"]}]}
    assert capture_evidence(observed, [], 1, ["North Shore"], []) == 0
    assert assess_page(observed, "North Shore")["category"] == "inaccessible_source"
    assert confirmation_digest("add", {}, observed) is None
    directory = DirectoryCollection("businesses", {"pages": [URL + "/1"]})
    move, problem = directory.advance(observed, 1, None)
    assert not move and "response" in problem
    assert not directory.state["records"]


@pytest.mark.parametrize("replacement", [False, True])
async def test_no_window_saved_from_partial_or_replaced_document(monkeypatch, replacement):
    from app.extraction import service
    from test_extraction import definition

    page = SimpleNamespace(url=URL)
    partial = SimpleNamespace(status=206)
    current = SimpleNamespace(status=200) if replacement else partial
    runner = SimpleNamespace(gate=AsyncMock(), response_for=lambda page: current)
    options = {"max_records_per_page": 10, "max_scrolls": 0, "ai_fallback": False}

    async def capture(*args):
        nonlocal current
        assert replacement, "A known range must not initiate a capture"
        current = partial
        return {"records": [], "truncated": False}

    monkeypatch.setattr(service, "capture", capture)
    with pytest.raises(ValueError, match="Incomplete document|Document replaced"):
        await service._capture_windows(runner, page, definition(), options, required=True)


@pytest.mark.parametrize("response", [None, SimpleNamespace(status=None)])
async def test_observed_browser_must_have_a_document_receipt(monkeypatch, response):
    from app.extraction import service
    from test_extraction import definition

    runner = SimpleNamespace(gate=AsyncMock(), tracking_navigation=True, response_for=lambda _: response)
    options = {"max_records_per_page": 10, "max_scrolls": 0, "ai_fallback": False}
    capture = AsyncMock()
    monkeypatch.setattr(service, "capture", capture)
    with pytest.raises(ValueError, match="Missing main document"):
        await service._capture_windows(runner, SimpleNamespace(url=URL), definition(), options, required=True)
    capture.assert_not_awaited()


def test_an_approved_table_needs_a_complete_observation():
    from app.cognition.skills.table_mapping import inspect_table
    from test_stage4_skill_mapping import GOAL, page

    observation, groups = page()
    assert inspect_table(GOAL, observation, groups, limit=50)
    observation["http_status"] = 206
    assert not inspect_table(GOAL, observation, groups, limit=50)


@pytest.mark.browser
async def test_general_document_status_survives_a_fragment_and_clears_on_full_replacement():
    """The mocked transport returns a partial document, then a complete one."""
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page()
            runner = SimpleNamespace(cfg={"navigation_timeout_ms": 2500}, screenshot=AsyncMock(return_value=None))
            controller = Controller(runner, page.context, page, {})
            body = f"<main>{QUOTE}</main>"
            await page.route("**/*", lambda route: route.fulfill(
                status=200 if route.request.url.endswith("full") else 206,
                body=body, content_type="text/html"))
            await page.goto(URL)
            await page.evaluate("location.hash = 'hours'")
            assert (await controller.observe())["http_status"] == 206
            await page.goto(URL + "/full")
            assert (await controller.observe())["http_status"] == 200
        finally:
            await browser.close()
