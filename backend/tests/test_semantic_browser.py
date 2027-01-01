"""Actual worker execution against authorised, disposable loopback pages."""

import pytest

import adaptive_probe
from field_transfer_probe import post
from app.jobs import claim
from app.worker import execute


@pytest.mark.browser
@pytest.mark.parametrize(
    "detail,complete",
    [
        ("A cable tool. It offers lasers. It does not require a license.", True),
        ("A cable tool. It offers lasers.", False),
        ("A cable tool. OtherCo offers lasers. It does not require a license.", False),
        ("A cable tool. It offers lasers. It does not require a license. It requires a license.", False),
    ],
)
async def test_inventory_evidence_gate(client, monkeypatch, detail, complete):
    await _check_inventory(
        client, monkeypatch, "List all cable tools that offer lasers and do not require a license.", detail, complete
    )


@pytest.mark.browser
@pytest.mark.parametrize(
    "objective,detail,complete",
    [
        ("Find all cable tools with a guard or a shield.", "A cable tool with a shield.", True),
        ("Show all cable tools with a guard and a shield.", "A cable tool with a shield.", False),
        (
            "List all cable tools that support PDF export and support folding.",
            "A cable tool. It supports PDF export. It supports folding.",
            True,
        ),
        ("List all cable tools that support PDF export and support folding.", "A cable tool with PDF export.", False),
    ],
)
async def test_inventory_conditions_through_worker(client, monkeypatch, objective, detail, complete):
    await _check_inventory(client, monkeypatch, objective, detail, complete)


async def _check_inventory(client, monkeypatch, objective, detail, complete):
    html = f"""<title>Inventory</title><main><h1>Tools</h1><p>2 results</p><section>
    <article><h2><a href="/one">First</a></h2><p>{detail}</p></article>
    <article><h2><a href="/two">Second</a></h2><p>Not a cable tool.</p></article>
    </section></main>"""
    monkeypatch.setattr(adaptive_probe, "pages", lambda _: {"/": (200, html)})
    with adaptive_probe.local_site(None) as (host, loads):
        site = post(
            client,
            "/api/websites",
            name="Equipment",
            allowed_domains=["127.0.0.1"],
            base_url=host + "/",
            authorized=True,
            configuration={
                "respect_robots": False,
                "delay_seconds": 0.1,
                "max_duration_seconds": 60,
                "screenshots": False,
                "retries": 0,
                "navigation_timeout_ms": 5000,
            },
        )
        job = post(
            client,
            "/api/agent/tasks",
            website_id=site["id"],
            objective=objective,
            mode="autonomous",
            max_steps=4,
            memory_enabled=False,
            visual_reasoning=False,
            session_persistence=False,
            allow_form_input=False,
            allow_search_input=False,
            allow_downloads=False,
        )
        await execute(*claim())
        saved = client.get("/api/agent/tasks/" + job["id"]).json()
        result = saved["result"]
        assert "directory" in result, (saved.get("error_message"), loads)
        assert result["verification"]["complete"] is complete, result.get("verification")
        assert (saved["status"] == "completed") is complete
        assert [r["name"] for r in result["directory"]["records"]] == (["First"] if complete else [])
        assert result["directory"]["unknown"] == int(not complete)


@pytest.mark.browser
async def test_browser_metadata_does_not_supply_a_missing_predicate():
    from playwright.async_api import async_playwright
    from app.agent.directory import READ_DIRECTORY, _classify

    async with async_playwright() as engine:
        browser = await engine.chromium.launch()
        try:
            page = await browser.new_page()
            for html, entity in [
                ('<p class="category">Cable tools</p>', "semantic:cable tools"),
                ('<p><a rel="tag" href="/tag/c">Cable tools</a></p>', "semantic:cable tools"),
                ("<p>A cable tool.</p><span>Coming soon.</span>", "semantic:cable tools"),
                ("<p>A cable tool.</p><span>Accessory for cable tools.</span>", "semantic:cable tools"),
                ('<a href="https://example.test/category/c">Cable tools</a>', "literal:tools:tag:Cable tools"),
                ('<p class="category">A</p><p class="category">B</p>', "literal:tools:category:A"),
                ("<p>A chatbot.</p><span>Discontinued.</span>", "ai chatbots"),
            ]:
                await page.set_content(
                    "<main><h1>Tools</h1><p>1 results</p><article><h2>"
                    '<a href="https://example.test/n">North</a></h2>' + html + "</article></main>"
                )
                batch = await page.evaluate(READ_DIRECTORY, {})
                assert _classify(entity, batch["rows"][0])[0] == "unknown"
        finally:
            await browser.close()
