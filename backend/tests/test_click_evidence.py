"""Verify browser actions independently of the destination page's claims."""

import pytest
from fastapi.responses import HTMLResponse

from app.agent.click_evidence import click_evidence
from app.fixture import app
from app.jobs import claim
from app.worker import execute
from test_agent import agent_config, agent_servers, new_task, set_url  # noqa: F401


def test_action_receipt_requires_the_observed_control_and_a_fresh_effect():
    target = {"element_id": "e2", "name": "Archive", "actionable": True}
    decision = {"decision": "CLICK", "target": {"element_id": "e2"}}
    before = {"url": "https://example.org/", "elements": [target]}
    outcome = {"semantic": target, "interaction": {"verified": True, "content_changed": True},
               "after_url": before["url"], "after_http_status": 200, "content_changed": True}
    assert click_evidence(4, decision, before, outcome)["step_id"] == 4
    for update in ({"navigation_direct": True}, {"navigation_recovery": True}, {"after_http_status": 404},
                   {"after_http_status": 206}, {"content_changed": False}, {"interaction": {"verified": False}},
                   {"semantic": dict(target, element_id="e1")}, {"semantic": dict(target, name="Inbox")}):
        assert click_evidence(4, decision, before, {**outcome, **update}) is None


@pytest.mark.browser
async def test_click_verification_uses_observed_target_without_landing_page_quotes(
        client, target, agent_config, agent_servers):  # noqa: F811
    def source():
        return HTMLResponse('<main><a href="/fixture-archive">Annual archive</a></main>')

    def destination():
        return HTMLResponse("<main>Records</main>")

    routes = list(app.router.routes)
    try:
        app.add_api_route("/fixture-library", source, methods=["GET"])
        app.add_api_route("/fixture-archive", destination, methods=["GET"])
        set_url(client, target, "/fixture-library")
        task = new_task(client, target, "Please click Annual archive", mode="autonomous")
        await execute(*claim())
        url = "/api/agent/tasks/" + task["id"]
        result = client.get(url).json()
        steps = client.get(url + "/steps").json()["items"]
        assert result["status"] == "completed", (result["error_message"], [s["outcome"] for s in steps])
        clicks = [s for s in steps if s["decision"].get("decision") == "CLICK"]
        assert len(clicks) == 1
        receipt, = result["result"]["evidence"]
        assert receipt["step_id"] == clicks[0]["id"]
        assert receipt["extraction_method"] == "browser_action"
        assert "Annual archive" in receipt["quote"]
        assert receipt["verification_status"] == "verified"
    finally:
        app.router.routes[:] = routes


@pytest.mark.browser
async def test_destination_text_alone_cannot_verify_an_unperformed_click(
        client, target, agent_config, agent_servers):  # noqa: F811
    def source():
        return HTMLResponse("<main>Annual archive contains last month's records.</main>")

    routes = list(app.router.routes)
    try:
        app.add_api_route("/fixture-text-only", source, methods=["GET"])
        set_url(client, target, "/fixture-text-only")
        task = new_task(client, target, "Click Annual archive", mode="autonomous")
        await execute(*claim())
        url = "/api/agent/tasks/" + task["id"]
        result = client.get(url).json()
        steps = client.get(url + "/steps").json()["items"]
        assert result["status"] != "completed"
        assert any("requires a verified browser action" in str(s["outcome"]) for s in steps)
    finally:
        app.router.routes[:] = routes
