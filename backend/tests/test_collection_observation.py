"""Observation integrity across directory and structured capture paths."""
from copy import deepcopy
import json
from types import SimpleNamespace

from playwright.async_api import async_playwright
import pytest

from app.agent import semantic_observer
from app.agent.collection_state import redact_url, sensitive_url
from app.agent.directory import READ_DIRECTORY, DirectoryCollection, directory_result
from app.agent.structure import READ_STRUCTURE, RecordCapture, add_capture
from app.security import Policy


URL = "https://example.test/catalog"
ENTITY = "semantic:torque wrenches"
TABLE = "<table><tbody><tr><td>West</td></tr><tr><td>East</td></tr></tbody></table>"


def cards(extra="", *, category="Torque wrench", query=""):
    return "".join(
        f'<article><h2><a href="{URL}/{name}{query}">{name}</a></h2>'
        f'<span itemprop="category">{category}</span>{extra}</article>' for name in ("Juniper", "Sage")
    )


def observed_group(*names):
    return {"label": "Equipment", "kind": "row", "truncated": False, "observed_count": len(names),
            "context": [f"{len(names)} items"], "records": [
                {"segments": [{"label": "Name", "value": name}, {"label": "Category", "value": "Torque wrench"}]}
                for name in names
            ]}


def collect(group, *, previous=None, url=URL, quoted=True, exhaustive=True, position=1):
    capture = RecordCapture(group=1, fields=[{"name": "Item", "position": position}], identity=1,
                            total_quote=group["context"][0] if quoted else None, exhaustive=exhaustive)
    return add_capture(previous or {}, group, capture, {"url": url}, 1, max_rows=50, max_bytes=50000,
                       exhaustive=False, enumeration=True)


def directory(batch, entity=ENTITY):
    state = {}
    collection = DirectoryCollection(entity, state)
    collection.advance({"url": URL, "directory": batch, "elements": []}, 1, Policy(["example.test"]))
    return state


@pytest.mark.parametrize("count", ["2 filters", "2 pages", "Only 2 left", "2", "Year 2026", "$2", "2 of 500",
                                   "Filters available 2", "Showing 3-4 of 2 items"])
def test_count_cannot_be_inferred_from_incidental_number(count):
    group = observed_group("Juniper", "Sage")
    group["context"] = [count]
    with pytest.raises(ValueError, match="count"):
        collect(group)


def test_count_cannot_be_cherry_picked_within_or_across_pages():
    group = observed_group("Juniper", "Sage")
    group["context"] = ["Showing 1-2 of 4 matching entries.", "2 items"]
    with pytest.raises(ValueError, match="conflicting counts"):
        collect(group)
    group["context"].pop()
    first = collect(group)
    assert first["expected_count"] == 4
    second = observed_group("Oak", "Fir")
    with pytest.raises(ValueError, match="conflicting counts"):
        collect(second, previous=first, url=URL + "?page=2", quoted=False)
    second["context"] = ["4 entries"]
    updated = collect(second, previous=first, url=URL + "?page=2")
    assert len(updated["records"]) == 4
    for change in ({"position": 2}, {"url": URL + "/other"}, {"url": URL + "#?q=narrow"}):
        with pytest.raises(ValueError):
            collect(second, previous=first, **change)
    second["declared_count"] = "400"
    with pytest.raises(ValueError, match="conflicting counts"):
        collect(second)


def test_projecting_a_name_cannot_remove_counterevidence_or_retain_an_ambiguous_identity():
    group = observed_group("Juniper", "Sage")
    row = group["records"][0]
    row["segments"].extend({"label": "Attribute", "value": str(i)} for i in range(11))
    denial = "This product is not a torque wrench."
    row["segments"].append({"label": "Description", "value": denial})
    assert denial in collect(group)["records"]["Juniper"]["observed_excerpts"]
    row["segments"][-1]["truncated"] = True
    with pytest.raises(ValueError, match="clipped"):
        collect(group)
    assert list(collect(group, exhaustive=False)["records"]) == ["Sage"]
    group = observed_group("Juniper", "juniper", "Sage")
    with pytest.raises(ValueError, match="identity"):
        collect(group)
    assert list(collect(group, exhaustive=False)["records"]) == ["Sage"]
    group = observed_group("Juniper", "Sage")
    group["records"][0]["segments"].append({"label": "Category", "value": "Book"})
    with pytest.raises(ValueError, match="competing category"):
        collect(group)


@pytest.mark.parametrize("name", ["token", "session", "session_id", "signature", "X-Amz-Signature",
                                  "access_token", "api_key", "%74oken", "client_secret"])
def test_credential_locations_do_not_become_public_evidence(name):
    for url in (URL + "?" + name + "=PRIVATE", URL + "#/route?" + name + "=PRIVATE"):
        assert sensitive_url(url) and "PRIVATE" not in redact_url(url)
        assert "PRIVATE" not in semantic_observer.Observer().sanitize("Details at " + url)
        with pytest.raises(ValueError, match="public evidence"):
            collect(observed_group("Juniper", "Sage"), url=url)
    assert redact_url(URL + "?page=2") == URL + "?page=2"


@pytest.fixture
async def catalog_page():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="<main></main>")
                             if route.request.url == URL else route.abort())
            await page.goto(URL)
            yield page
        finally:
            await browser.close()


@pytest.mark.browser
async def test_live_filter_state_is_shared_by_cards_tables_and_structured_results(catalog_page):
    active = [
        '<form><select name="category"><option>All</option><option selected>Outdoor</option></select></form>',
        '<fieldset><legend>Filters</legend><input type="checkbox" checked></fieldset>',
        '<button aria-label="Price filter" aria-pressed="true">Free</button>',
        '<div role="group" aria-label="Filter options"><span role="checkbox" aria-checked="true">New</span></div>',
        '<input type="search" value="outdoor">',
    ]
    neutral = [
        '<form><select name="category"><option>All categories</option><option>Outdoor</option></select></form>',
        '<fieldset aria-label="Pricing filter"><button aria-pressed="true">All pricing</button></fieldset>',
        '<select name="sort"><option>Latest</option></select><input type="search" value=" ">',
        '<label><input type="checkbox" checked>Subscribe</label><button aria-pressed="true">Grid view</button>',
        '<input type="search" hidden value="unused">',
    ]
    for control in active + neutral:
        await catalog_page.set_content(f"<main><h1>Products</h1>{control}<p>2 items</p>{cards()}{TABLE}</main>")
        for table in (False, True):
            batch = await catalog_page.evaluate(READ_DIRECTORY, {"table": table})
            assert batch["filtered"] == (control in active), control
            result = directory_result(directory(batch, "table rows" if table else ENTITY))
            assert result["verification"]["complete"] == (control in neutral), control
        groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 1000, "rows": 30})
        group = next(g for g in groups if g["kind"] == "row")
        assert group["filtered"] == (control in active)
        if control in active:
            assert not group["static_table"]
            with pytest.raises(ValueError, match="filtered"):
                collect(group)


@pytest.mark.browser
async def test_programmatic_selection_without_dom_event_invalidates_snapshot(catalog_page, monkeypatch):
    monkeypatch.setattr(semantic_observer, "time", SimpleNamespace(
        monotonic=lambda: 1, perf_counter=semantic_observer.time.perf_counter))
    await catalog_page.set_content('<select name="category"><option>All</option><option>Indoor</option></select>' + TABLE)
    observer = semantic_observer.Observer()
    clear = await observer.observe(catalog_page, "t1", directory="table rows")
    assert not clear["directory"]["filtered"]
    await catalog_page.locator("select").evaluate("e=>e.selectedIndex=1")
    active = await observer.observe(catalog_page, "t1", directory="table rows")
    assert active["directory"]["filtered"] and not active["observation_metrics"]["collection_cache_hit"]


@pytest.mark.browser
async def test_directory_claims_require_unclipped_unambiguous_visible_evidence(catalog_page):
    for extra in (
        '<p>' + 'Public information. ' * 40 + 'Not a torque wrench.</p>',
        '<p>' + 'Description. ' * 130 + 'Not a torque wrench.</p>',
        '<span itemprop="category">Book</span>',
        '<h3><a href="https://example.test/other">Another identity</a></h3>',
        '<span aria-hidden="true">Private text</span>',
        '<span style="opacity:0">Concealed text</span>',
    ):
        await catalog_page.set_content("<main><h1>Products</h1><p>2 products</p>" + cards(extra) + "</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY)
        result = directory_result(directory(batch))
        assert result["partial"] and not result["claims"]
    third = f'<aside></aside><section><article><a href="{URL}/other">Third</a></article></section>'
    await catalog_page.set_content("<p>2 products</p><section>" + cards() + "</section>" + third)
    assert (await catalog_page.evaluate(READ_DIRECTORY))["truncated"]


@pytest.mark.browser
async def test_claims_and_coverage_are_bound_to_the_original_observation(catalog_page):
    await catalog_page.set_content("<h1>Products</h1><p>2 products</p>" + cards())
    valid = directory(await catalog_page.evaluate(READ_DIRECTORY))
    assert directory_result(valid)["verification"]["complete"]
    for field, value in (("source_url", URL + "/changed"), ("id", "forged"), ("step_id", 99), ("quote", "Replaced")):
        changed = deepcopy(valid)
        next(iter(changed["records"].values()))[field] = value
        assert not directory_result(changed)["claims"]
        DirectoryCollection(ENTITY, changed)
        assert not changed["records"] and directory_result(changed)["partial"]
    valid["totals"] = [1]
    valid["records"].popitem()
    assert directory_result(valid)["partial"]


@pytest.mark.browser
async def test_static_table_fallback_never_resolves_conflicting_or_clipped_evidence(catalog_page):
    for content in (
        "<p>2 rows</p><p>400 rows</p>" + TABLE,
        "<p>Showing 8-9 of 2 rows</p>" + TABLE,
        "<p>Showing 1-2 of 400</p><p>2 records</p>" + TABLE,
        "<p>2 rows</p>" + TABLE.replace("<table>", '<table aria-rowcount="400">'),
        TABLE.replace("West", "W" * 251), TABLE.replace("<tr>", "<tr hidden>", 1),
    ):
        await catalog_page.set_content(content)
        batch = await catalog_page.evaluate(READ_DIRECTORY, {"table": True})
        assert batch["truncated"] and directory_result(directory(batch, "table rows"))["partial"]


@pytest.mark.browser
async def test_private_descendants_and_signed_links_do_not_enter_public_observations(catalog_page):
    private = ('<span contenteditable="true">PRIVATE_EDIT</span><div aria-hidden="true">PRIVATE_HIDDEN</div>'
               '<form><p>PRIVATE_FORM</p><input type="password" value="PRIVATE_VALUE"></form><p>PRIVATE_VALUE</p>')
    await catalog_page.set_content("<main><h1>Products</h1><p>2 items</p>" + cards(private, query="?token=PRIVATE_LINK") + "</main>")
    observer = semantic_observer.Observer()
    for mode in ({"directory": ENTITY}, {"structure": True}):
        observation = await observer.observe(catalog_page, "t1", **mode)
        assert "PRIVATE_" not in json.dumps(observation)
        assert "PRIVATE_" not in json.dumps(observer.structural_groups)


@pytest.mark.browser
async def test_category_and_tag_paragraphs_cannot_mask_a_competing_identity(catalog_page):
    markup = "".join(
        f'<article><h2><a href="{URL}/{name}">{name}</a></h2>'
        '<p itemprop="category">Electric forklift</p><p data-tag-label>Warehouse</p>'
        '<p>Diesel forklift.</p></article>' for name in ("Juniper", "Sage")
    )
    await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{markup}</main>")
    batch = await catalog_page.evaluate(READ_DIRECTORY, {"subject": "electric forklifts"})
    result = directory_result(directory(batch, "semantic:electric forklifts"))
    assert result["partial"] and not result["claims"]
    assert {row["description"] for row in batch["rows"]} == {"Diesel forklift."}
    assert all(row["topics"] == ["Warehouse"] and row["category"] == "Electric forklift" for row in batch["rows"])


@pytest.mark.browser
async def test_changed_location_cannot_upgrade_a_failed_document_or_authorize_a_private_path(catalog_page):
    from app.agent.controller import Controller
    from app.security import PolicyError

    page = catalog_page
    runner = SimpleNamespace(
        policy=Policy(["example.test"], {"excluded_patterns": ["https://example.test/hidden*"]}),
        cfg={"navigation_timeout_ms": 2000}, options={}, objective="List all torque wrenches.",
    )
    controller = Controller(runner, page.context, page, {})
    runner.response_for = lambda _: controller.tabs["t1"]["last_response"]
    runner.screenshot = lambda _: None
    content = f"<main><h1>Products</h1><p>2 products</p>{cards()}</main>"
    await page.route(URL + "/denied", lambda route: route.fulfill(status=403, content_type="text/html", body=content))
    await page.goto(URL + "/denied#catalog")
    for path in ("/denied#catalog", "/products"):
        await page.evaluate("path=>history.replaceState({},'',path)", path)
        observation = await controller.observe(directory=ENTITY)
        assert observation["http_status"] == 403
        state = {}
        _, reason = DirectoryCollection(ENTITY, state).advance(observation, 1, runner.policy)
        assert reason and not state["records"]
    await page.evaluate("history.replaceState({},'', '/hidden/products')")
    with pytest.raises(PolicyError):
        await controller.observe(directory=ENTITY)
    state = {}
    _, reason = DirectoryCollection(ENTITY, state).advance(dict(observation, url=page.url, http_status=200), 1, runner.policy)
    assert "authorized" in reason and not state["records"]


@pytest.mark.browser
async def test_unfamiliar_selection_groups_and_collapsed_filters_never_certify_the_whole_set(catalog_page):
    for group in (
        '<fieldset><legend>Color</legend><label><input type=checkbox checked>Blue</label></fieldset>',
        '<fieldset><legend>Finish</legend><label><input type=radio checked>Smooth</label></fieldset>',
        '<nav><button role=tab>All</button><button role=tab aria-selected=true>Available only</button></nav>',
        '<select name=area><option>All districts</option><option selected>West</option></select>',
        '<details><summary>Refine</summary><input type=checkbox checked></details>',
    ):
        await catalog_page.set_content(f"<main><h1>Products</h1>{group}<p>2 products</p>{cards()}</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY, {"subject": "torque wrenches"})
        assert batch["filtered"], group
        assert directory_result(directory(batch))["partial"]


@pytest.mark.browser
async def test_replaced_and_hidden_records_invalidate_both_caches(catalog_page):
    def content(name):
        detail = "<p>This tool applies a measured turning force to fasten bolts on mechanical assemblies.</p>"
        return f"<main><h1>Products</h1><p>2 products</p>{cards(detail).replace('Juniper', name)}</main>"

    page = catalog_page
    observer = semantic_observer.Observer()

    async def scan():
        return await observer.observe(page, "t1", goal="List all torque wrenches", directory=ENTITY, research=True)

    await page.set_content(content("Old"))
    assert (await scan())["directory"]["rows"][0]["name"] == "Old"
    await page.evaluate("""markup => {
        const root=document.createElement('html');
        root.innerHTML='<head></head><body>'+markup+'</body>';
        document.documentElement.replaceWith(root);
    }""", content("Replaced"))
    assert (await scan())["directory"]["rows"][0]["name"] == "Replaced"
    await page.set_content("<style></style>" + content("Rewritten"))
    rewritten = await scan()
    assert rewritten["directory"]["rows"][0]["name"] == "Rewritten"
    assert rewritten["research_chunks"]
    await page.evaluate("document.styleSheets[0].insertRule('article {display:none;}')")
    hidden = await scan()
    assert not (hidden.get("directory") or {}).get("rows")
    assert "Rewritten" not in str(hidden["research_chunks"])
    assert not hidden["observation_metrics"]["evidence_cache_hit"]


@pytest.mark.browser
async def test_card_repeated_title_does_not_splice_non_contiguous_support(catalog_page):
    from app.agent.membership import observed_item

    function = "The tool applies a measured turning force to fasten bolts on mechanical assemblies."
    for extra, ambiguous in (("Updated August 2024", False), ("This is only a case.", True),
                             ("Not designed for bolts", True)):
        text = "".join(
            f'<article><a href="{URL}/{name}">{name}</a><div><a rel="tag" href="/topics/metal">Metal</a></div>'
            f'<div>{extra}</div><h2>{name}</h2><div>{function}</div>'
            '<div>Adjustable head</div></article>' for name in ("Elm", "Cedar")
        )
        await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{text}</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY, {"subject": "torque wrenches"})
        for row in batch["rows"]:
            assert row["description"] == f"{function} Adjustable head"
            assert row["description"] in row["quote"]
            assert row["classification_conflict"] is ambiguous
            assert row["topics"] == ["Metal"]
        state = directory(batch)
        assert len(state["records"]) == 2
        for row in state["records"].values():
            assert observed_item(ENTITY, "Find torque wrenches", row)["description"] == row["description"]
            assert bool(row.get("classification_conflict")) is ambiguous


@pytest.mark.browser
async def test_long_contiguous_body_retains_late_counterevidence_within_bound(catalog_page):
    text = "Details of the reinforced enclosure and its weatherproof fittings. " * 10
    for suffix, cut in (("This is only a sleeve.", False), (text, True)):
        markup = cards(f"<p>{text}{suffix}</p>")
        await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{markup}</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY, {"subject": "torque wrenches"})
        assert batch["truncated"] is cut
        for row in batch["rows"]:
            assert len(row["description"]) <= 1000
            assert cut or row["description"].endswith(suffix)
        assert directory_result(directory(batch))["partial"]


@pytest.mark.browser
async def test_model_votes_cannot_promote_metadata_or_a_competing_identity(catalog_page):
    from app.agent.classification import reviewable

    for description, category in [
        ('<p itemprop="keywords">This is a torque wrench.</p>', ""),
        ('<div>Tags: <span data-tag-label>Torque wrench for tightening bolts</span></div>', ""),
        ("<p>This is a manual for torque wrenches.</p>", ""),
        ("<p>This is a bicycle helmet.</p>", ""),
        ("<div>This is a bicycle helmet.</div><p>Heavy duty.</p>", "Torque wrench"),
    ]:
        markup = cards(description, category=category)
        await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{markup}</main>")
        state = directory(await catalog_page.evaluate(READ_DIRECTORY, {"subject": "torque wrenches"}))
        assert len(state["records"]) == 2
        for row in state["records"].values():
            assert row["classification"] == "unknown"
            assert not reviewable(ENTITY, row)
        assert directory_result(state)["partial"]
