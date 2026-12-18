"""A named overlay link may repeat, but never supply, a card's evidence."""

import json

import pytest

from app.agent.directory import READ_DIRECTORY, directory_result
from app.agent.structure import READ_STRUCTURE
from test_collection_observation import catalog_page, directory  # noqa: F401


def listing(*, label="{name}", clipped="{name}", heading="{name}", extra="", between=""):
    children = "".join(
        f'<div style="position:relative"><a href="/unit/{name}" aria-label="{label.format(name=name)}" '
        'style="position:absolute;inset:0"><span style="position:absolute;clip-path:inset(50%)">'
        f'{clipped.format(name=name)}</span></a>{between}<section><h2>{heading.format(name=name)}</h2>'
        '<p itemprop="category">Torque wrench</p><p>Adjustable handle with a locking nut.</p>'
        f'{extra}</section></div>' for name in ("North", "South")
    )
    return f"<main><h1>Products</h1><p>2 products</p><div>{children}</div></main>"


@pytest.mark.browser
async def test_only_visible_content_is_used_when_an_overlay_link_repeats_its_title(catalog_page):  # noqa: F811
    entity = "semantic:entries labeled torque wrench"
    for html in (listing(), listing().replace("h2>", "div>")):
        await catalog_page.set_content(html)
        batch = await catalog_page.evaluate(READ_DIRECTORY, {})
        assert len(batch["rows"]) == 2
        assert directory_result(directory(batch, entity))["verification"]["complete"]
        for item in batch["rows"]:
            assert item["quote"] == item["name"] + " Torque wrench Adjustable handle with a locking nut."
            assert item["description"] == "Adjustable handle with a locking nut."
            assert not item["classification_conflict"]
    for change in [
        {"label": "Different label"}, {"clipped": "MARK_HIDDEN"}, {"heading": "Unrelated"},
        {"extra": '<p style="opacity:0">MARK_HIDDEN</p>'}, {"extra": '<form><input value="MARK_HIDDEN"></form>'},
        {"between": "discontinued"}, {"between": "<span>accessories only</span>"},
    ]:
        await catalog_page.set_content(listing(**change))
        batch = await catalog_page.evaluate(READ_DIRECTORY, {})
        assert "MARK_HIDDEN" not in json.dumps(batch)
        assert not directory_result(directory(batch, entity))["verification"]["complete"]


@pytest.mark.browser
async def test_rendered_case_keeps_label_topic_and_description_runs_separate(catalog_page):  # noqa: F811
    cards = "".join(
        f'<article><h2><a href="/{item}">{item}</a></h2>'
        '<p style="text-transform:capitalize" itemprop="category">text editor</p>'
        '<p style="text-transform:uppercase"><b rel="tag">print</b> import a straße map.</p></article>'
        for item in ("Sable", "Pearl")
    )
    page = catalog_page
    await page.set_content(f"<main><h1>Products</h1><p>2 products</p><section>{cards}</section></main>")
    batch = await page.evaluate(READ_DIRECTORY, {})
    assert len(batch["rows"]) == 2
    for row in batch["rows"]:
        assert row["topics"] == ["PRINT"]
        assert row["category"] == "Text Editor"
        assert row["description"] == "IMPORT A STRASSE MAP."
        assert not row["classification_conflict"]
    groups = await page.evaluate(READ_STRUCTURE, {"nodes": 1000, "rows": 40})
    records = next(group["records"] for group in groups if group["observed_count"] == 2)
    for record in records:
        assert not record["truncated"]
        parts = {(s["label"], s["value"]) for s in record["segments"]}
        assert {("Category", "Text Editor"), ("Tags", "PRINT"), ("", "IMPORT A STRASSE MAP.")} <= parts
