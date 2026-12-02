import json

import httpx
import pytest

from app.agent.model import ModelClient, cloud_output_limit
from test_cloud_failover import Reply, cloud, success  # noqa: F401


async def test_schema_and_json_mode_rejections_recover_in_same_chain(cloud, monkeypatch):  # noqa: F811
    from app.agent import capability_registry
    monkeypatch.setattr(capability_registry, "registry", capability_registry.CapabilityRegistry())
    cloud.ai_model = "openai/gpt-oss-20b"
    cloud.ai_reasoning_effort = "auto"
    original, requests = httpx.AsyncClient, []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body["reasoning_effort"] == "low"
        if "response_format" in body:
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        return success()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    result = await ModelClient().request("verify", {}, Reply, lambda *args: (1, 1))
    assert result.status == "ok"
    assert [row.get("response_format", {}).get("type") for row in requests] == ["json_schema", "json_object", None]
    assert all(row["model"] == cloud.ai_model for row in requests)


def test_verification_has_output_room_but_respects_operator_ceiling():
    payload = {"success_criteria": ["Answer the question using observed evidence"]}
    assert cloud_output_limit("verify", payload, 4096) >= 2048
    assert cloud_output_limit("verify", payload, 800) == 800


async def test_short_recommendation_teaser_prefers_observed_source():
    from app.agent.runner import AgentRunner
    from types import SimpleNamespace
    runner = object.__new__(AgentRunner)
    runner.objective = "Recommend writing tools for researchers"
    runner.recommendation_mode = True
    runner.comparison_mode = False
    runner.options = {"success_criteria": [runner.objective]}
    runner.memory = {"evidence": [{"id": "teaser", "quote": "Writing tools researchers use."}], "visited_urls": []}
    runner.policy = SimpleNamespace(check=lambda url: url)
    result = await runner.research_decision({"url": "https://example.test/", "elements": [
        {"role": "link", "actionable": True, "name": "Writing tools for researchers", "href": "https://example.test/guide"},
    ]})
    assert result.decision == "NAVIGATE" and result.url == "https://example.test/guide"


@pytest.mark.browser
async def test_linked_descriptions_are_retained_but_metadata_urls_are_not_facts():
    from playwright.async_api import async_playwright
    from app.agent.research import READ_RESEARCH
    quote = "A reference assistant helps students organize lecture notes, locate original sources, and prepare revision questions for independent study."
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(f'<main><h1>Student tools</h1><div><a href="/reference">{quote}</a></div></main>'
                                   '<script type="application/ld+json">{"url":"https://example.test/student-tools-reference-guide"}</script>')
            rows = await page.evaluate(READ_RESEARCH, ["students", "student", "tools"])
            assert any(row["quote"] == quote for row in rows)
            assert not any(row["quote"].startswith("https://") for row in rows)
        finally:
            await browser.close()
