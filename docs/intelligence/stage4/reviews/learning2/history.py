"""Independently verify exact value collisions and subject display in history."""
from dataclasses import replace
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

from sqlalchemy import select

from app.cognition.memory.service import Scope, context
from app.config import settings
from app.db import Job, MemoryEntry, MemoryLink, transaction
import field_transfer_probe as fields
from probe import MEMORY, SKILLS, TEST, record, task_id
from test_stage4_field_review import lab  # noqa: F401


SUBJECTS = ("Pinewood Pond", "Pinewood Pond Annex", "Fern Ridge")
REPEATED, NEXT = "FR-309", "ED-550"


async def display(browser, client, site):
    """Count rendered semantic cards that name the subject alongside the value."""
    entry = Path(__file__).with_name("panel.tsx")
    frontend = entry.parents[5] / "frontend"
    bundle = subprocess.run([
        str(frontend / "node_modules/.bin/esbuild"), "--bundle", "--format=iife", "--jsx=automatic",
        "--loader:.css=empty", "--loader=tsx", '--define:process.env.NODE_ENV="production"',
    ], input=entry.read_bytes(), capture_output=True, check=True, cwd=frontend).stdout.decode()
    browser_context = await browser.new_context(service_workers="block")
    page = await browser_context.new_page()
    page.set_default_timeout(6000)

    async def handle(route):
        req = route.request
        url = urlsplit(req.url)
        if (req.method != "GET" or url.hostname != "127.0.0.1"
                or url.netloc != urlsplit(site["base_url"]).netloc):
            return await route.abort()
        if url.path == "/":
            return await route.fulfill(body="<html><div id='root'></div></html>", content_type="text/html")
        if not url.path.startswith((MEMORY, SKILLS)):
            return await route.abort()
        response = client.get(url.path + "?" + url.query)
        return await route.fulfill(body=response.content, status=response.status_code, content_type="application/json")

    try:
        await page.route("**/*", handle)
        await browser_context.route_web_socket("**/*", lambda route: route.close())
        await page.goto(site["base_url"].removesuffix("local"))
        await page.evaluate("id => window.reviewScope = id", site["id"])
        await page.add_script_tag(content=bundle)
        await page.locator("select").first.select_option(value=site["id"])
        await page.locator("select").nth(1).select_option(value="semantic")
        cards = page.locator(".memory-list article").filter(has_text="Archive number: " + REPEATED)
        await cards.nth(len(SUBJECTS)-1).wait_for()
        texts = [x.casefold() for x in await cards.all_inner_texts()]
        expected = [name.casefold() for name in SUBJECTS]
        # Prefer the more specific name for overlapping subject prefixes.
        labels = [max((s for s in expected if s in text), key=len, default="") for text in texts]
        record("history", "subject_display", {"bound": len(expected), "cards": len(expected)},
               bound=len(set(labels) - {""}), cards=len(texts))
    finally:
        await browser_context.close()


def check_context(scope, sources, case, question, subject=None):
    with transaction() as session:
        rows = [item for item in context(session, scope, question, 4000)["items"] if item["kind"] == "research"]
    selected = sum(r.get("subject") == (subject or "").casefold()
                   and r["content"] == "Archive number: " + REPEATED
                   and r["provenance"][0]["reference"] == "task:" + sources[subject] for r in rows if subject)
    wanted = int(bool(subject))
    record("history", case, {"selected": wanted, "hints": wanted}, selected=selected, hints=len(rows))


async def test_history(client, lab, monkeypatch):  # noqa: F811
    create, browser = lab
    site = create()
    monkeypatch.setattr(settings(), "memory_vector_enabled", False)
    monkeypatch.setattr(settings(), "memory_context_tokens", 4000)
    sources = {}
    for name in SUBJECTS:
        result = await fields.attempt(client, browser, site, replace(TEST, source=name, original=REPEATED), "training")
        assert result["verified"]
        sources[name] = task_id(site)
    with transaction() as session:
        scope = Scope(session.get(Job, sources[SUBJECTS[0]]).owner, site["id"])
    for n, name in enumerate(SUBJECTS):
        check_context(scope, sources, f"subject_{n}", f"What is the archive number of {name}?", name)
    check_context(scope, sources, "prefix_only", "What is the archive number of Pinewood?")
    check_context(scope, sources, "other_predicate", "What is the library number of Pinewood Pond?")
    check_context(scope, sources, "unknown_extension", "What is the archive number of Pinewood Pond Annex East?")
    await display(browser, client, site)
    revised = replace(TEST, source=SUBJECTS[0], original=NEXT)
    result = await fields.attempt(client, browser, site, revised, "training")
    assert result["verified"]
    with transaction() as session:
        records = session.scalars(select(MemoryEntry).filter_by(owner=scope.owner, namespace=site["id"],
                                                               category="semantic")).all()
        disputed = [r.id for r in records if r.state == "disputed" and r.subject == SUBJECTS[0].casefold()]
        linked = session.scalars(select(MemoryLink).where(MemoryLink.source_id.in_(disputed),
                                                        MemoryLink.target_id.in_(disputed),
                                                        MemoryLink.relation == "contradicts")).all()
        record("history", "conflict", {"records": 4, "disputed": 2, "edges": 1},
               records=len(records), disputed=len(disputed), edges=len(linked))
    check_context(scope, sources, "preserve_disagreement", "What is the archive number of Pinewood Pond?")
    for n, name in enumerate(SUBJECTS[1:], 1):
        check_context(scope, sources, f"retained_{n}", f"What is the archive number of {name}?", name)
