"""Inline browser checks isolated from public sites and HTTP fixtures."""

import json

from playwright.async_api import async_playwright
import pytest

from app.agent.research import READ_RESEARCH, capture_evidence


@pytest.mark.browser
async def test_passages_preserve_boundaries_and_exclude_nested_private_content():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: route.abort())
            private = [
                "<span aria-hidden=true>MarkerB</span>",
                "<span contenteditable>MarkerC</span>",
                "<span role=dialog>MarkerD</span>",
                "<span contenteditable='plaintext-only'>MarkerE</span>",
            ]
            blocks = "".join(f"<p>Town spending number {i} was reported with {tag} details.</p>"
                             for i, tag in enumerate(private))
            amount = "area " * 136 + "annual cost EUR 452019. Town income was EUR 4100 last year."
            assert amount[:700].endswith("4520")
            await page.set_content(
                "<main><h1>Town reports <span aria-hidden=true>MarkerA</span></h1>"
                "<p>Town spending remained unchanged last year.</p>"
                f"{blocks}<p>{amount}</p>"
                "<script type='application/ld+json'>"
                '{"MarkerF":"Town evidence lists a budget for next year."}</script></main>'
            )
            observed = await page.evaluate(READ_RESEARCH, ["town", "income", "cost"])
            assert "Marker" not in json.dumps(observed)
            assert all(not row["quote"].endswith("4520") for row in observed)
            assert any(row["quote"] == "Town income was EUR 4100 last year." for row in observed)
            assert any(row["method"] == "json_ld" for row in observed)
        finally:
            await browser.close()


@pytest.mark.browser
async def test_observed_ranking_context_does_not_cross_shadow_roots():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(
                "<main><h1>1. Coastal logistics</h1><div id='port'></div><script>"
                "document.getElementById('port').attachShadow({mode:'open'}).innerHTML="
                "'<p>The mountain route handles inland traffic.</p>';</script></main>"
            )
            observed = await page.evaluate(READ_RESEARCH, ["mountain"])
            mountain = next(row for row in observed if "mountain" in row["quote"])
            assert not mountain["heading"] and "item_name" not in mountain
        finally:
            await browser.close()


def test_partial_response_cannot_supply_a_complete_observation():
    captured = []
    page = {"http_status": 206, "url": "https://example.org/report",
            "research_chunks": [{"quote": "A shipping manifest declares that freight has arrived.",
                                 "heading": "Freight", "entities": ["Freight"]}]}
    assert capture_evidence(page, captured, 1, ["Freight"], ["Freight"]) == 0
    assert not captured


@pytest.mark.browser
async def test_card_subject_applies_only_to_its_own_first_description():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content("""
            <main><article><h2>Delta</h2>
            <p>Inspects heating systems in commercial buildings.</p>
            <p>Ships different machinery to a second location.</p></article>
            <article><p>Delivers additional supplies to the south entrance.</p></article>
            <article><h2>Lambda</h2><p>Raises funds for an educational project.</p>
              <h3>Other work</h3></article>
            <p>Provides sailing lessons for absolute beginners.</p></main>""")
            rows = await page.evaluate(READ_RESEARCH, ["buildings"])
            records = {row["quote"].split()[0]: row.get("record_subject") for row in rows}
            assert records == {"Inspects": "Delta", "Ships": None, "Delivers": None,
                               "Raises": None, "Provides": None}
        finally:
            await browser.close()
