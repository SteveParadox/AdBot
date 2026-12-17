"""Exhaustive table reads need independent evidence for inventory and pagination."""
import pytest

from app.agent.directory import READ_DIRECTORY, DirectoryCollection, directory_result
from app.agent.structure import READ_STRUCTURE, RecordCapture, add_capture, capture_digest
from app.security import Policy
from test_collection_observation import TABLE, URL, catalog_page  # noqa: F401


async def tables(page, *, before="", after="", table=TABLE):
    await page.set_content(f"<main><h1>Locations</h1>{before}{table}{after}</main>")
    batch = await page.evaluate(READ_DIRECTORY, {"table": True})
    groups = await page.evaluate(READ_STRUCTURE, {"nodes": 1000, "rows": 30})
    return batch, next(group for group in groups if group["kind"] == "row")


def capture(group, quote, *, previous=None, url=URL, step=1):
    proposal = RecordCapture(group=group["id"], fields=[{"name": "Area", "position": 1}], identity=1,
                             total_quote=quote, exhaustive=True)
    return add_capture(previous or {}, group, proposal, {"url": url}, step, max_rows=200, max_bytes=100000,
                       exhaustive=True)


def read(batch, *, route=None, url=URL, step=1, elements=()):
    route = route or DirectoryCollection("table rows", {})
    action, reason = route.advance({"url": url, "directory": batch, "elements": elements}, step, Policy(["example.test"]))
    return action, directory_result(route.state, reason or None)["verification"]["complete"]


@pytest.mark.browser
async def test_visible_inventory_expressions_disable_static_fallback_and_can_be_quoted(catalog_page):  # noqa: F811
    for counter in (
        "Showing 1 to 2 of 6 rows", "Rows 1–2 of 6", "Records 1-2 out of 6", "Total rows: 6",
        "Results 1–2 of 6", "1–2 of 6 entries", "Showing 1 — 2 of 6", "6 records",
    ):
        batch, group = await tables(catalog_page, before=f"<span>{counter}</span>")
        assert batch["total"] == 6 and not batch["unpaginated"], counter
        assert not read(batch)[1] and not group["static_table"], counter
        assert capture(group, counter)["expected_count"] == 6


@pytest.mark.browser
async def test_detect_unlabelled_active_and_reverse_pagination_without_granting_new_actions(catalog_page):  # noqa: F811
    for controls in (
        "<p>Page 1 of 3</p>", '<div role="status">Page 2 / 3</div>',
        '<nav><span aria-current="page">1</span><a href="?page=2">2</a></nav>',
        '<div role="navigation"><span aria-current="page">1</span><button>2</button></div>',
        '<a href="?page=1">1</a> <a href="?page=2">2</a>',
        '<a href="?page=2" title="Next page">›</a>', '<button aria-label="Go to next page">»</button>',
        '<button aria-labelledby="advance">»</button><span id="advance">Next page</span>',
        "<button>Show more rows</button>", "<button>Go to next page</button>",
        '<a rel="prev" href="?page=1">←</a><span aria-current="page">2</span>',
        '<nav><a href="?page=1">Previous page</a><span aria-current="page">2</span></nav>',
    ):
        for count in ("", "<p>2 rows</p>"):
            batch, group = await tables(catalog_page, before=count, after=controls)
            assert not batch["unpaginated"] and not group["static_table"], controls
            assert read(batch) == (None, False), controls
            if count:
                with pytest.raises(ValueError):
                    capture(group, "2 rows")


@pytest.mark.browser
async def test_independent_visible_counterevidence_cannot_be_omitted_by_the_mapping(catalog_page):  # noqa: F811
    for other in ("<h2>6 rows</h2>", "<div><strong>6</strong> rows</div>", "<span>6 items</span>",
                  "<p>Rows 3–4 of 2</p>", "<p>Showing 1 to 1 of 2 entries</p>", "<p>Page 4 of 2</p>",
                  "<p>Showing 1 to 2 of 6 rows</p>", "<p>Rows 2–1 of 2</p>"):
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", after=other)
        assert not group["static_table"] and not read(batch)[1], other
        with pytest.raises(ValueError):
            capture(group, "2 rows")
    for table in (TABLE.replace("<table>", '<table aria-rowcount="6">'),
                  TABLE.replace("<table>", "<table><caption>6 entries</caption>")):
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", table=table)
        assert not read(batch)[1]
        with pytest.raises(ValueError):
            capture(group, "2 rows")


@pytest.mark.browser
async def test_unpaginated_positive_controls_and_coincidental_numbers(catalog_page):  # noqa: F811
    for unrelated in ("", "<p>2 filters</p>", "<h2>2026</h2>", "<span>Rows per page: 6</span>",
                      "<p style='opacity:0'>6 rows</p>", '<button hidden>Show more rows</button>',
                      '<nav><a href="/archive">Archives</a></nav>'):
        batch, group = await tables(catalog_page, before=unrelated)
        assert group["static_table"] and batch["unpaginated"] and read(batch)[1], unrelated
    for disabled in ('<nav aria-label="Pages"><button disabled>Next page</button></nav>',
                     '<button aria-disabled="true">Show more rows</button>'):
        assert not read((await tables(catalog_page, after=disabled))[0])[1]
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", after=disabled)
        assert read(batch)[1] and capture(group, "2 rows")["expected_count"] == 2
    batch, group = await tables(catalog_page, before="<p>2 rows</p>",
                                table=TABLE.replace("<table>", '<table aria-rowcount="2">'))
    assert read(batch)[1] and capture(group, "2 rows")["expected_count"] == 2


@pytest.mark.browser
async def test_verified_total_and_progress_allow_existing_authorized_two_page_traversal(catalog_page):  # noqa: F811
    url = URL + "?page=2"
    first, group = await tables(catalog_page, before="<p>Rows 1–2 of 4</p>",
                                after='<p>Page 1 of 2</p><a rel="next" href="?page=2">Next</a>')
    route = DirectoryCollection("table rows", {})
    action, done = read(first, route=route, elements=[{"role": "link", "visible": True, "name": "Next",
                                                       "rel": "next", "actionable": True, "href": url}])
    assert not done and action.decision == "NAVIGATE" and action.url == url
    previous = capture(group, "Rows 1–2 of 4")
    second, group = await tables(catalog_page, before="<p>Rows 3–4 of 4</p>",
                                 after='<p>Page 2 of 2</p><a href="?page=1">Previous</a><button disabled>Next</button>',
                                 table=TABLE.replace("West", "South").replace("East", "North"))
    assert read(second, route=route, url=url, step=2) == (None, True)
    state = capture(group, "Rows 3–4 of 4", previous=previous, url=url, step=2)
    assert state["expected_count"] == len(state["records"]) == 4


@pytest.mark.browser
async def test_forward_evidence_outweighs_an_earlier_matching_total(catalog_page):  # noqa: F811
    first, group = await tables(catalog_page, before="<p>4 records</p>", after="<p>Page 1 of 3</p>")
    route = DirectoryCollection("table rows", {})
    assert not read(first, route=route)[1]
    previous = capture(group, "4 records")
    second, group = await tables(catalog_page, after="<p>Page 2 of 3</p>",
                                 table=TABLE.replace("West", "South").replace("East", "North"))
    assert not read(second, route=route, url=URL + "?page=2", step=2)[1]
    with pytest.raises(ValueError):
        capture(group, None, previous=previous, url=URL + "?page=2", step=2)


@pytest.mark.browser
async def test_counterevidence_in_adjacent_text_combined_status_and_numbered_controls(catalog_page):  # noqa: F811
    for notice in (
        "Rows 1–2 of 6", "Page 1 of 3", "<footer>Results: 6</footer>",
        "<p>Page 1 of 3 • 2 rows</p>", "<output>Showing 1 to 2 of 6 rows (Page 1 of 3)</output>",
        '<p>Showing <b>1</b>–<b>2</b> of <b>6</b> entries</p>',
        '<div><button aria-current="page">1</button><button>2</button></div>',
        '<nav><ul><li>Page 1 of 3</li></ul></nav>',
        '<div><button>1</button> <button>2</button> <button>3</button></div>',
    ):
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", after=notice)
        assert not read(batch)[1] and not group["static_table"], notice
        with pytest.raises(ValueError):
            capture(group, "2 rows")


@pytest.mark.browser
async def test_missing_or_revised_page_bounds_do_not_certify_the_previous_total(catalog_page):  # noqa: F811
    first, group = await tables(catalog_page, before="<p>4 rows</p>", after="<p>Page 1 of 3</p>")
    previous = capture(group, "4 rows")
    for terminal in ("", "<p>Page 2 of 2</p>", "<p>Page 3 of 3</p>"):
        route = DirectoryCollection("table rows", {})
        assert not read(first, route=route)[1]
        second, group = await tables(catalog_page, before="<p>4 rows</p>", after=terminal,
                                     table=TABLE.replace("West", "South").replace("East", "North"))
        assert not read(second, route=route, url=URL + "?page=2", step=2)[1], terminal
        with pytest.raises(ValueError):
            capture(group, "4 rows", previous=previous, url=URL + "?page=2", step=2)


@pytest.mark.browser
async def test_overflow_and_untrusted_rows_cannot_supply_coverage(catalog_page):  # noqa: F811
    oversized = "<span>Entry</span>" * 1001 + "<p>Page 1 of 3</p>"
    batch, group = await tables(catalog_page, before="<p>2 rows</p>", after=oversized)
    assert not read(batch)[1] and not group["static_table"]
    with pytest.raises(ValueError):
        capture(group, "2 rows")
    batch, group = await tables(catalog_page, table=TABLE.replace("West", "6 rows").replace("East", "Page 1 of 3"))
    assert read(batch)[1] and group["static_table"]


@pytest.mark.browser
async def test_missing_row_positions_and_page_only_summaries_are_partial(catalog_page):  # noqa: F811
    for positions in ((1, 3), (3, 4), (2, 2)):
        indexed = TABLE.replace("<tr>", '<tr aria-rowindex="{}">').format(*positions)
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", table=indexed)
        assert not read(batch)[1], positions
        with pytest.raises(ValueError):
            capture(group, "2 rows")
    indexed = TABLE.replace("<tr>", '<tr aria-rowindex="{}">').format(1, 2)
    batch, group = await tables(catalog_page, before="<p>2 rows</p>", table=indexed)
    assert read(batch)[1] and capture(group, "2 rows")["expected_count"] == 2
    for pages in ("3 pages", "Page 2"):
        batch, group = await tables(catalog_page, after=f"<output>{pages}</output>")
        assert not read(batch)[1] and not group["static_table"], pages


@pytest.mark.browser
async def test_resume_binding_includes_page_history(catalog_page):  # noqa: F811
    batch, group = await tables(catalog_page, before="<p>2 rows</p>")
    route = DirectoryCollection("table rows", {})
    assert read(batch, route=route)[1]
    route.state["table_progress"]["batches"] += 1
    assert directory_result(route.state)["partial"]
    state = capture(group, "2 rows")
    signature = capture_digest("List all rows", state, [])
    state["table_progress"]["batches"] += 1
    assert capture_digest("List all rows", state, []) != signature


@pytest.mark.browser
async def test_footer_controls_and_independent_bodies_are_not_data_coverage(catalog_page):  # noqa: F811
    footer = "<tfoot><tr><td><button>Show more rows</button></td></tr></tfoot>"
    batch, group = await tables(catalog_page, before="<p>2 rows</p>", table=TABLE.replace("</table>", footer + "</table>"))
    assert not read(batch)[1]
    with pytest.raises(ValueError):
        capture(group, "2 rows")
    for tag in ("tbody", "tfoot"):
        extra = f"<{tag}><tr><td>Up</td></tr><tr><td>Down</td></tr></{tag}>"
        table = TABLE.replace("</table>", extra + "</table>")
        batch, group = await tables(catalog_page, before="<p>2 rows</p>", table=table)
        assert read(batch)[1] == (tag == "tfoot")
        groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 1000, "rows": 30})
        for candidate in (g for g in groups if g["kind"] == "row"):
            if tag == "tfoot" and candidate["id"] == group["id"]:
                assert len(capture(candidate, "2 rows")["records"]) == 2
            else:
                with pytest.raises(ValueError):
                    capture(candidate, "2 rows")
        if tag == "tbody":
            batch, _ = await tables(catalog_page, before="<p>4 rows</p>", table=table)
            assert len(batch["rows"]) == 4 and read(batch)[1]
