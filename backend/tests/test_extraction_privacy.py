"""Only inert labels and reserved domains. Every browser route is fulfilled in memory."""
import json
from types import SimpleNamespace

import pytest
from playwright.async_api import async_playwright
from sqlalchemy import select

from app.agent.model import ModelClient
from app.browser import Runner
from app.db import (
    DataChange, ExtractedRecord, ExtractionIssue, ExtractionRun, Frontier, Job, RecordRevision, Session, transaction,
)
from app.extraction.engine import process_record
from app.extraction.persistence import finish, issue, save_page
from app.extraction.service import AIRecord, EvidenceValue, enrich, extract_page
from app.jobs import claim
from app.security import Policy
from test_extraction import definition, normalized, setup_dataset

SOURCE = "https://example.test/list"
MARK = "INERT_TEST_LABEL"
SIGNED = SOURCE + "?signature=" + MARK


@pytest.fixture
def start(client, monkeypatch):
    async def offline(self, url):
        assert self.check(url) == SOURCE
        return ["192.0.2.1"]

    monkeypatch.setattr(Policy, "resolve", offline)

    def create(*, schema=None, **options):
        target = client.post("/api/websites", json={
            "name": "Offline catalogue",
            "base_url": SOURCE,
            "authorized": True,
            "allowed_domains": ["example.test"],
            "configuration": {"max_depth": 2, "max_pages": 20, "navigation_timeout_ms": 10000},
        })
        target.raise_for_status()
        _, dataset = setup_dataset(client, target.json(), options, schema)
        client.post(f"/api/extraction/datasets/{dataset['id']}/run").raise_for_status()
        return Runner(*claim())

    return create


@pytest.fixture
async def rendered():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            async def ready(doc):
                page = await browser.new_page(service_workers="block")
                await page.route("**/*", lambda route: route.fulfill(body=doc, content_type="text/html"))
                return page

            yield ready
        finally:
            await browser.close()


def assert_public(session):
    for table in (ExtractionIssue, ExtractedRecord, DataChange, RecordRevision, Frontier, ExtractionRun):
        for row in session.execute(select(table.__table__)).mappings():
            assert MARK not in json.dumps(dict(row), default=str)


@pytest.mark.parametrize("change", [
    {"product_url": "/item?sig=" + MARK},
    {"product_url": "//example.test/item#access_token=" + MARK},
    {"product_url": "/item?sort=asc&amp;api%5Fkey=" + MARK},
    {"name": "See /item?auth=" + MARK},
    {"name": "See " + SIGNED},
    {"name": "See //example.test/?X-Amz-Signature=" + MARK},
    {"_evidence": {"name": "See item#/route?sid=" + MARK}},
])
def test_normalization_cannot_hide_private_original_or_evidence(change):
    values = {"name": "New", "price": "$1", "product_url": "/p", **change}
    with pytest.raises(ValueError, match="private"):
        process_record(values, definition(), SOURCE)


@pytest.mark.parametrize("linked", [
    [{"url": "/asset?signature=" + MARK}],
    [{"access_token": MARK}],
    {"items": {"links": ["https://example.test/item#otp=" + MARK]}},
])
def test_private_values_in_structured_fields(linked):
    schema = definition()
    schema["fields"]["details"] = {"selector": "article", "type": "list" if isinstance(linked, list) else "object"}
    with pytest.raises(ValueError, match="private"):
        process_record({"name": "A", "product_url": "/p", "details": json.dumps(linked)}, schema, SOURCE)


@pytest.mark.parametrize("path", ["/item?title=Session&sort=asc", "/item?keynote=read#details", "/item#signatures"])
def test_public_relative_urls_preserve_original_and_normalized(path):
    record = process_record({"name": "Session", "price": "$1", "product_url": path}, definition(), SOURCE)
    assert record["validation_status"] == "valid"
    assert record["data"]["product_url"] == "https://example.test" + path.split("#")[0]
    assert record["original"]["product_url"] == path


def test_sql_rechecks_source_fields_and_diagnostics(start):
    runner = start()
    row = normalized()
    row["original"]["product_url"] = "/product?signature=" + MARK
    save_page(runner.id, runner.token, SOURCE, [row, normalized(name="Public")])
    save_page(runner.id, runner.token, SIGNED, [normalized(name="Private")])
    issue(runner.id, runner.token, SIGNED, "navigation", {"http_status": 403})
    issue(runner.id, runner.token, SOURCE, "validation", {"detail": SIGNED})
    with Session() as session:
        assert_public(session)
        assert session.scalar(select(ExtractedRecord)).data["name"] == "Public"
        assert session.get(ExtractionRun, runner.id).truncated


async def test_mixed_rows_mark_capture_partial_without_deleting_unseen_records(start, monkeypatch):
    runner = start(confirm_missing=True)
    save_page(runner.id, runner.token, SOURCE, [normalized(name="Historical")])
    with transaction() as session:
        old = session.scalar(select(ExtractedRecord))
        old.last_job_id = None
        session.scalar(select(Frontier)).crawl_status = "visited"

    async def captured(*args):
        return {"text": "", "truncated": False, "records": [
            {"name": "Current", "price": "$3", "product_url": "/public"},
            {"name": "Private", "price": "$9", "product_url": SIGNED},
        ]}

    monkeypatch.setattr("app.extraction.service.capture", captured)
    await extract_page(runner, SimpleNamespace(url=SOURCE))
    with transaction() as session:
        job = session.get(Job, runner.id)
        job.status = "completed"
        finish(session, job)
    with Session() as session:
        run = session.get(ExtractionRun, runner.id)
        assert run.status == "partial" and run.truncated and run.invalid_count > 0
        rows = {row.data["name"]: row for row in session.scalars(select(ExtractedRecord))}
        assert set(rows) == {"Current", "Historical"}
        assert rows["Historical"].missing_count == 0
        assert_public(session)


async def test_ready_transition_cannot_replace_extraction_source(start, monkeypatch):
    runner = start(ready_selector=".product")
    page = SimpleNamespace(url=SOURCE)
    captured = []

    class Ready:
        def filter(self, **_kwargs):
            return self

        @property
        def first(self):
            return self

        async def wait_for(self, **_kwargs):
            page.url = SIGNED

    async def record(*args):
        captured.append(True)
        return {"text": "", "truncated": False, "records": [{"name": "Private", "product_url": "/i"}]}

    page.locator = lambda *_: Ready()
    monkeypatch.setattr("app.extraction.service.capture", record)
    await extract_page(runner, page)
    with Session() as session:
        assert not captured and session.get(ExtractionRun, runner.id).invalid_count > 0
        assert_public(session)


async def test_model_projection_requires_public_verbatim_evidence(start, monkeypatch):
    runner = start(ai_fallback=True)
    snap = runner.snapshot["extraction"]
    payloads = []
    quote = "Orion"

    async def response(self, kind, payload, *args, **kwargs):
        payloads.append(payload)
        return AIRecord(values={"name": EvidenceValue(value=quote, quote=quote)})

    monkeypatch.setattr(ModelClient, "request", response)

    async def fill(text):
        return await enrich(runner, snap["definition"], {}, text, snap["options"])

    runner.extraction_source = SIGNED
    with pytest.raises(ValueError):
        await fill("Public")
    assert not payloads
    runner.extraction_source = SOURCE
    result = await fill("Orion\n" + SIGNED + "\nsee /more?auth=" + MARK)
    assert result == {"name": "Orion", "_evidence": {"name": "Orion"}}
    assert MARK not in json.dumps(payloads)
    quote = "[redacted]"
    with pytest.raises(ValueError):
        await fill("Orion\n" + SIGNED)
    assert MARK not in json.dumps(payloads)


async def test_private_raw_or_private_schema_never_dispatches(start, monkeypatch):
    runner = start(ai_fallback=True)
    runner.extraction_source = SOURCE
    snap = runner.snapshot["extraction"]
    calls = []

    async def response(*args, **kwargs):
        calls.append(True)
        return AIRecord(values={})

    monkeypatch.setattr(ModelClient, "request", response)
    for raw, instructions in (({"product_url": SIGNED}, ""), ({}, "Check " + SIGNED)):
        schema = {**snap["definition"], "ai_instructions": instructions}
        with pytest.raises(ValueError):
            await enrich(runner, schema, raw, "Orion", snap["options"])
    assert not calls


@pytest.mark.browser
async def test_chromium_records_and_selected_pagers_are_independently_filtered(start, rendered):
    runner = start(pagination_selector="a[rel=next]")
    doc = f"""
    <article class=product><h2 class=name>North</h2><a class=product-url href="/p?sku=1">View</a></article>
    <article class=product><h2 class=name>South</h2><a class=product-url href="/p#token={MARK}">View</a></article>
    <article class=product><h2 class=name>West</h2><a class=product-url href="/p?signature={MARK}">View</a></article>
    <a rel=next href="/next?signature={MARK}">Next</a><a rel=next href="/next#token={MARK}">Next</a>
    <a rel=next href="/catalog?page=2">Next</a>"""
    page = await rendered(doc)
    for source in (SIGNED, SOURCE + "#token=" + MARK):
        await page.goto(source)
        await extract_page(runner, page)
        assert MARK not in runner.extraction_source
        with Session() as session:
            assert session.scalar(select(ExtractedRecord)) is None
            assert list(session.scalars(select(Frontier.normalized_url))) == [SOURCE]
            assert_public(session)
    await page.goto(SOURCE)
    await extract_page(runner, page)
    with Session() as session:
        assert_public(session)
        assert [row.data["name"] for row in session.scalars(select(ExtractedRecord))] == ["North"]
        assert set(session.scalars(select(Frontier.normalized_url))) == {SOURCE, "https://example.test/catalog?page=2"}
        run = session.get(ExtractionRun, runner.id)
        assert run.truncated and run.invalid_count > 0
        assert run.pages == 1 and run.valid_count == 1


@pytest.mark.browser
async def test_sensitive_controls_are_excluded_before_storage(start, rendered):
    schema = definition()
    schema["fields"]["name"]["attribute"] = "value"
    runner = start(schema=schema)
    doc = f"""
    <article class=product><input class=name value="Public"><a class=product-url href="/p">a</a></article>
    <article class=product><input type=password class=name value="{MARK}"><a class=product-url href="/q">b</a></article>
    <article class=product><input autocomplete=one-time-code class=name value="{MARK}"><a class=product-url href="/r">c</a></article>"""
    page = await rendered(doc)
    await page.goto(SOURCE)
    await extract_page(runner, page)
    with Session() as session:
        assert_public(session)
        assert [row.data["name"] for row in session.scalars(select(ExtractedRecord))] == ["Public"]
        assert session.get(ExtractionRun, runner.id).truncated


@pytest.mark.browser
@pytest.mark.parametrize("depth", [1, 2])
async def test_selected_pager_inherits_crawl_depth_across_document_change(start, rendered, depth):
    runner = start(pagination_selector="a[rel=next]")
    runner.cfg.update(respect_robots=False, screenshots=False, scroll=False, wait_until="domcontentloaded")
    with transaction() as session:
        parent = session.scalar(select(Frontier))
        parent.depth = depth
        identifier = parent.id
    doc = """
    <script>history.replaceState({}, "", "/current#details")</script>
    <article class=product><h2 class=name>Plain</h2><a class=product-url href="/a">View</a></article>
    <a rel=next href="/next">Continue</a>"""
    page = await rendered(doc)
    _, _, error = await runner.visit(page, SOURCE, frontier_id=identifier)
    assert not error and page.url.endswith("/current#details")
    with Session() as session:
        run = session.get(ExtractionRun, runner.id)
        assert run.valid_count == 1 and run.invalid_count == 0
        child = session.scalar(select(Frontier).where(Frontier.id != identifier))
        if depth < runner.cfg["max_depth"]:
            assert child.depth == depth + 1 and not run.truncated
        else:
            assert child is None and run.truncated


@pytest.mark.parametrize("links", [[SIGNED], [SOURCE + "#token=" + MARK], [SOURCE] * 51])
async def test_pager_omission_alone_invalidates_complete_coverage(start, monkeypatch, links):
    runner = start(pagination_selector="a.next")

    class Links:
        async def evaluate_all(self, *_args):
            return links

    async def capture(*args):
        return {"text": "", "truncated": False, "records": [{"name": "Current", "product_url": "/one"}]}

    monkeypatch.setattr("app.extraction.service.capture", capture)
    await extract_page(runner, SimpleNamespace(url=SOURCE, locator=lambda _selector: Links()))
    with Session() as session:
        run = session.get(ExtractionRun, runner.id)
        assert run.valid_count == 1 and run.truncated
        assert list(session.scalars(select(Frontier.normalized_url))) == [SOURCE]
        assert_public(session)


@pytest.mark.browser
async def test_credential_named_hidden_controls_do_not_become_field_values(start, rendered):
    schema = definition()
    schema["fields"]["name"]["attribute"] = "value"
    runner = start(schema=schema)
    doc = f"""
    <article class=product><input type=hidden name=product_id class=name value="Public"><a class=product-url href="/p">a</a></article>
    <article class=product><input type=hidden name=access_token class=name value="{MARK}"><a class=product-url href="/q">b</a></article>
    <article class=product><input type=hidden name=csrf class=name value="{MARK}"><a class=product-url href="/r">c</a></article>"""
    page = await rendered(doc)
    await page.goto(SOURCE)
    await extract_page(runner, page)
    with Session() as session:
        assert_public(session)
        assert [row.data["name"] for row in session.scalars(select(ExtractedRecord))] == ["Public"]
        assert session.get(ExtractionRun, runner.id).truncated


@pytest.mark.parametrize("text", ["Note auth=\n", "Note auth\n=", "Note auth:  \n"])
async def test_ambiguous_wrapped_access_value_stays_out_of_model(start, monkeypatch, text):
    runner = start(ai_fallback=True)
    runner.extraction_source = SOURCE
    snap = runner.snapshot["extraction"]
    payloads = []

    async def response(self, kind, payload, *args, **kwargs):
        payloads.append(payload)
        return AIRecord(values={})

    monkeypatch.setattr(ModelClient, "request", response)
    with pytest.raises(ValueError, match="private"):
        await enrich(runner, snap["definition"], {}, text + MARK, snap["options"])
    assert not payloads


@pytest.mark.parametrize("echo", [False, True])
async def test_masked_ambiguity_keeps_other_rows_and_prevents_exhaustive_claims(start, monkeypatch, echo):
    runner = start(ai_fallback=True)

    async def capture(*args):
        return {"text": "Public detail\n" + SIGNED, "truncated": False, "records": [
            {"name": "First", "price": "$5", "product_url": "/one"},
            {"name": "Second", "price": None, "product_url": "/two"},
        ]}

    async def response(self, kind, payload, *args, **kwargs):
        assert MARK not in json.dumps(payload)
        return AIRecord(values={"price": EvidenceValue(value="[redacted]", quote="[redacted]")} if echo else {})

    monkeypatch.setattr("app.extraction.service.capture", capture)
    monkeypatch.setattr(ModelClient, "request", response)
    await extract_page(runner, SimpleNamespace(url=SOURCE))
    with transaction() as session:
        job = session.get(Job, runner.id)
        job.status = "completed"
        finish(session, job)
    with Session() as session:
        names = set(row.data["name"] for row in session.scalars(select(ExtractedRecord)))
        assert names == ({"First"} if echo else {"First", "Second"})
        run = session.get(ExtractionRun, runner.id)
        assert run.status == "partial" and run.truncated
        assert_public(session)


@pytest.mark.browser
async def test_private_metadata_parent_cannot_be_flattened_into_plain_field(start, rendered):
    schema = definition()
    schema["fields"]["name"] = {"method": "jsonld", "path": "options.authorization.value"}
    runner = start(schema=schema)
    doc = f"""
    <script type="application/ld+json">{{"@type":"Product","options":{{"authorization":{{"value":"{MARK}"}}}}}}</script>
    <article class=product><a class=product-url href="/p">View</a></article>"""
    page = await rendered(doc)
    await page.goto(SOURCE)
    await extract_page(runner, page)
    with Session() as session:
        assert_public(session)
        assert session.scalar(select(ExtractedRecord)) is None
        assert session.get(ExtractionRun, runner.id).truncated
