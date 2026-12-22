"""A current document can attest an unqualified physical field, not arbitrary present-tense prose."""
import pytest

from app.agent import source_scope
from app.agent.answer_scope import requirement_supported, research_gaps
from app.agent.research import rendered_context


def read(question, quote, *, owner="South Wharf", change=""):
    name = "South Wharf"
    objective = f"Visit {name}. {question}"
    spec = {"objective": objective, "success_criteria": [objective]}
    chunk = {"heading": owner, "quote": quote, "standalone_field": True}
    if change == "record":
        chunk["record_subject"] = "Other Harbour"
    page = {"url": "https://harbour.test/main", "title": name, "http_status": 200, "research_chunks": [chunk]}
    memory = {"planning": {"specification": spec}}
    assert source_scope.observe(memory, name, page)
    observed = {"id": "one", "step_id": 2, "quote": quote, "url": page["url"], **rendered_context(chunk, name)}
    rows = [observed]
    memory["evidence"] = rows
    if change == "rewritten":
        memory["evidence"] = [{**observed, "step_id": 6}]
    if change == "missing":
        memory.pop("source_anchor")
    if change == "dated":
        source_scope.observe(memory, name, {**page, "research_chunks": [{"heading": owner, "quote": quote}]})
    if change == "different":
        source_scope.observe(memory, name, {**page, "research_chunks": [{**chunk, "quote": "Depth: 2 m"}]})
    if change == "conflict":
        source_scope.observe(memory, name, {**page, "research_chunks": [chunk, {**chunk, "quote": "Depth: 2 m"}]})
    if change == "other":
        observed["url"] += "/elsewhere"
    if change == "forged":
        memory.pop("source_anchor")
        observed["current_read"] = True
    checks = [{"criterion": objective, "met": True, "evidence_ids": ["one"]}]
    claims = [{"text": quote, "evidence_ids": ["one"]}]
    return (requirement_supported(spec, objective, ["one"], rows, memory=memory),
            not research_gaps(spec, checks, rows, claims, memory=memory))


@pytest.mark.parametrize("quote", ["Depth: 3 m", "Weight: 4 kg", "Width: 18 ft"])
def test_exact_physical_field(quote):
    label = quote.split(":")[0].lower()
    assert read(f"What is the current {label} of South Wharf?", quote) == (True, True)


@pytest.mark.parametrize("change", ["dated", "missing", "different", "conflict", "other", "forged", "rewritten", "record"])
def test_unbound_or_disputed_field(change):
    assert read("What is the current depth of South Wharf?", "Depth: 3 m", change=change) == (False, False)


@pytest.mark.parametrize("quote", [
    "Depth: 3 kg", "Depth: 3 m in 2010", "Proposed depth: 3 m",
    "Depth: 3 m. Depth: 4 m", "Depth: 3 m. It was filled.", "Width: 3 m",
])
def test_qualified_or_incompatible(quote):
    assert read("What is the current depth of South Wharf?", quote) == (False, False)


def test_different_record():
    assert read("What is the current depth of South Wharf?", "Depth: 3 m", owner="Elsewhere") == (False, False)


@pytest.mark.browser
async def test_standalone_read_rejects_other_statements_and_temporal_metadata():
    from playwright.async_api import async_playwright
    from app.agent.research import READ_RESEARCH

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.route("**/*", lambda route: route.abort())
            for extra in ("", "<footer>As of May 2020</footer>", "<aside>Draft</aside>",
                          '<meta name="date" content="2015-01-01">', '<time datetime="2001-01-01"></time>',
                          "<header>Archived data</header>", "<section>Depth: 5 m</section>"):
                await page.set_content("<title>South Wharf</title><article><h2>South Wharf</h2>"
                                       f"<p>Depth: 3 m</p></article>{extra}")
                rows = await page.evaluate(READ_RESEARCH, ["depth"])
                first = next(r for r in rows if r["quote"] == "Depth: 3 m")
                assert bool(first.get("standalone_field")) is (not extra)
        finally:
            await browser.close()
