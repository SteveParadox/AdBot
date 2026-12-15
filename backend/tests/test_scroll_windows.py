import asyncio
from types import SimpleNamespace

import pytest
from playwright.async_api import async_playwright
from sqlalchemy import select

from app.db import ExtractedRecord, ExtractionRun, Session
from app.extraction.service import capture_windows
from app.jobs import claim
from test_extraction import definition, setup_dataset


@pytest.mark.browser
@pytest.mark.parametrize("limit,expected,reason", [(8, ["A", "B", "C"], "no_new_records"),
                                                    (2, ["A", "B"], "record_limit")])
async def test_recycled_delayed_records_survive_fixed_height(client, target, limit, expected, reason):
    options = {"max_scrolls": 5, "max_records_per_page": limit, "scroll_container": "#list"}
    _, dataset = setup_dataset(client, target, options)
    client.post(f"/api/extraction/datasets/{dataset['id']}/run").raise_for_status()
    identifier, token = claim()
    runner = SimpleNamespace(id=identifier, token=token, gate=asyncio.Event())
    runner.gate.set()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page()
            await page.set_content("""
                <base href="https://example.org/"> <div id="list" style="height:100px;overflow:auto">
                  <div style="height:600px">
                    <div class="product"><span class="name">A</span><span class="price">$12</span>
                      <a class="product-url" href="https://example.org/A">view</a>
                    </div>
                  </div>
                </div>
                <script>
                let batch = 0;
                document.querySelector('#list').addEventListener('wheel', () => {
                    const name = ['B', 'C', 'A'][batch++ % 3];
                    setTimeout(() => {
                        document.querySelector('.name').textContent = name;
                        document.querySelector('a').href = 'https://example.org/' + name;
                    }, 80);
                });
                </script>""")
            assert await capture_windows(runner, page, definition(), dataset["options"], True)
        finally:
            await browser.close()
    with Session() as session:
        run = session.get(ExtractionRun, identifier)
        assert run.truncated and run.usage["last_scroll_stop"] == reason
        assert run.valid_count == len(expected)
        assert sorted(row.data["name"] for row in session.scalars(select(ExtractedRecord))) == expected


async def test_pause_then_cancel_preserves_committed_window(client, target, monkeypatch):
    _, dataset = setup_dataset(client, target, {"max_scrolls": 3})
    client.post(f"/api/extraction/datasets/{dataset['id']}/run").raise_for_status()
    identifier, token = claim()
    runner = SimpleNamespace(id=identifier, token=token, gate=asyncio.Event())
    runner.gate.set()

    async def first(*args):
        runner.gate.clear()
        return {"text": "", "records": [{"name": "A", "price": "$2", "product_url": "/a"}], "truncated": False}

    monkeypatch.setattr("app.extraction.service.capture", first)
    page = SimpleNamespace(url="https://example.org/")
    task = asyncio.create_task(capture_windows(runner, page, definition(), dataset["options"], True))
    try:
        async with asyncio.timeout(10):
            while not task.done():
                with Session() as session:
                    if session.get(ExtractionRun, identifier).valid_count:
                        break
                await asyncio.sleep(.02)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    with Session() as session:
        assert session.get(ExtractionRun, identifier).valid_count == 1


async def test_visible_end_marker_is_distinct_from_scroll_budget(client, target, monkeypatch):
    _, dataset = setup_dataset(client, target, {"max_scrolls": 2, "scroll_end_selector": ".end"})
    client.post(f"/api/extraction/datasets/{dataset['id']}/run").raise_for_status()
    identifier, token = claim()
    runner = SimpleNamespace(id=identifier, token=token, gate=asyncio.Event())
    runner.gate.set()

    async def capture(*args):
        return {"text": "", "records": [{"name": "A", "price": "$2", "product_url": "/a"}], "truncated": False}

    class Marker:
        def filter(self, *, visible):
            assert visible
            return self

        async def count(self):
            return 1

    monkeypatch.setattr("app.extraction.service.capture", capture)
    page = SimpleNamespace(url="https://example.org/", locator=lambda selector: Marker())
    await capture_windows(runner, page, definition(), dataset["options"], True)
    with Session() as session:
        run = session.get(ExtractionRun, identifier)
        assert run.valid_count == 1 and not run.truncated
        assert run.usage["last_scroll_stop"] == "observed_end"
