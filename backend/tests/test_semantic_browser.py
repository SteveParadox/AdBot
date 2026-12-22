"""Actual worker execution against authorised, disposable loopback pages."""
import pytest

import adaptive_probe
from field_transfer_probe import post
from app.jobs import claim
from app.worker import execute


@pytest.mark.browser
@pytest.mark.parametrize("detail,complete", [
    ("A cable tool. It offers lasers. It does not require a license.", True),
    ("A cable tool. It offers lasers.", False),
    ("A cable tool. OtherCo offers lasers. It does not require a license.", False),
    ("A cable tool. It offers lasers. It does not require a license. It requires a license.", False),
])
async def test_inventory_evidence_gate(client, monkeypatch, detail, complete):
    html = f"""<title>Inventory</title><main><h1>Tools</h1><p>2 results</p><section>
    <article><h2><a href="/one">First</a></h2><p>{detail}</p></article>
    <article><h2><a href="/two">Second</a></h2><p>Not a cable tool.</p></article>
    </section></main>"""
    monkeypatch.setattr(adaptive_probe, "pages", lambda _: {"/": (200, html)})
    with adaptive_probe.local_site(None) as (host, loads):
        site = post(client, "/api/websites", name="Equipment", allowed_domains=["127.0.0.1"],
                    base_url=host+"/", authorized=True, configuration={
                        "respect_robots": False, "delay_seconds": .1, "max_duration_seconds": 60,
                        "screenshots": False, "retries": 0, "navigation_timeout_ms": 5000})
        job = post(client, "/api/agent/tasks", website_id=site["id"],
                   objective="List all cable tools that offer lasers and do not require a license.",
                   mode="autonomous", max_steps=4, memory_enabled=False, visual_reasoning=False,
                   session_persistence=False, allow_form_input=False, allow_search_input=False,
                   allow_downloads=False)
        await execute(*claim())
        saved = client.get("/api/agent/tasks/" + job["id"]).json()
        result = saved["result"]
        assert "directory" in result, (saved.get("error_message"), loads)
        assert result["verification"]["complete"] is complete, result.get("verification")
        assert (saved["status"] == "completed") is complete
        assert [r["name"] for r in result["directory"]["records"]] == (["First"] if complete else [])
        assert result["directory"]["unknown"] == int(not complete)
