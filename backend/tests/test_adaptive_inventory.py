"""Real browser, worker, observation checkpoint and field lineage on a temporary origin."""

from __future__ import annotations

from copy import deepcopy
from urllib.parse import urlsplit

import pytest
from sqlalchemy import select
from starlette.responses import HTMLResponse
from starlette.routing import Route

from app.config import settings
from app.db import AgentStep, AgentTask, Job, transaction
from app.jobs import claim
from app.worker import execute
from test_browser import fixture_server  # noqa: F401

OBJECTIVE = "Find all rigs that lift cargo and have a handle. Show each Rig code."


@pytest.fixture
def observed_site(client, target, fixture_server, monkeypatch):  # noqa: F811
    from app.fixture import app

    pages = {
        "/copper": """<main><h1>Rigs</h1><p>3 records</p>
          <article><h2>Left</h2><p>This rig lifts cargo and has no handle.</p></article>
          <article><h2><a href="/fiber">Angle</a></h2><p>This rig lifts cargo.</p></article>
          <nav><a rel="next" href="/umber">⏩</a></nav></main>""",
        "/umber": """<main><h1>Rigs</h1><p>3 records</p>
          <article><h2>Square</h2><p>This rig lifts cargo and has a handle.</p>
            <dl><dt>Rig code</dt><dd>R7</dd></dl></article>
          <nav><a rel="prev" href="/copper">⏪</a></nav></main>""",
        "/fiber": """<main><h1>Angle</h1><p>It has a handle.</p>
           <dl><dt>Rig code</dt><dd>F9</dd></dl></main>""",
    }
    visits = []

    async def serve(request):
        visits.append((request.method, request.url.path))
        return HTMLResponse(pages[request.url.path])

    monkeypatch.setattr(app.router, "routes", [Route(path, serve) for path in pages] + app.router.routes)
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    changes = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    changes.update(base_url=target["base_url"] + "copper", authorized=True)
    changes["configuration"] = {**target["configuration"], "max_duration_seconds": 100, "screenshots": False}
    created = client.patch("/api/websites/" + target["id"], json=changes)
    assert created.status_code == 200, created.text
    return pages, visits


async def run(client, target, goal=OBJECTIVE, limit=8):
    r = client.post(
        "/api/agent/tasks",
        json=dict(website_id=target["id"], objective=goal, adaptive=True, max_steps=limit, mode="autonomous"),
    )
    assert r.status_code == 201, r.text
    identifier = r.json()["id"]
    await execute(*claim())
    return client.get("/api/agent/tasks/" + identifier).json()


def stored(identifier):
    with transaction() as db:
        task = db.get(AgentTask, identifier)
        captured = db.scalars(select(AgentStep).where(AgentStep.job_id == identifier).order_by(AgentStep.number)).all()
        return deepcopy(task.memory), [(s.id, deepcopy(s.observation), deepcopy(s.decision)) for s in captured]


@pytest.mark.browser
async def test_pages_and_missing_evidence_reach_real_checkpoints(client, target, observed_site, monkeypatch):
    from app.agent import directory, classification, routing

    def legacy(*args, **kwargs):
        pytest.fail("Category-sensitive helper entered adaptive inference")

    for module, attr in (
        (directory, "_classify"),
        (directory, "matching_collection"),
        (directory, "directory_link"),
        (routing, "directory_intent"),
        (classification, "primary_chatbot_role"),
    ):
        monkeypatch.setattr(module, attr, legacy)
    result = await run(client, target)
    memory, steps = stored(result["id"])
    assert result["model_calls"] == 0
    assert sorted(observed_site[1]) == [("GET", path) for path in sorted(observed_site[0])], result.get("error")
    assert len(steps) == 3
    rows = {r["name"]: r for r in memory["directory"]["records"].values()}
    assert {k: r["classification"] for k, r in rows.items()} == {
        "Left": "excluded",
        "Angle": "match",
        "Square": "match",
    }
    assert rows["Angle"]["fields"] == {"Rig code": "F9"}
    assert rows["Square"]["fields"] == {"Rig code": "R7"}
    ids = {s for s, _, _ in steps}
    assert len({w["step_id"] for w in rows["Angle"]["witnesses"]}) == 2
    for r in rows.values():
        assert r["decision"]["evaluator_digest"] == memory["planning"]["specification"]["evaluator"]["digest"]
        assert all(w["step_id"] in ids and r["name"] in w["quote"] for w in r["witnesses"])
        assert all(p["condition"] for p in r["decision"]["findings"])
    assert all(s[2]["decision"] == "NAVIGATE" for s in steps[:-1])


@pytest.mark.browser
async def test_detail_about_another_subject_cannot_fill_a_gap(client, target, observed_site):
    pages, visits = observed_site
    pages["/fiber"] = pages["/fiber"].replace("Angle", "Different")
    result = await run(client, target)
    memory, _ = stored(result["id"])
    assert ("GET", "/fiber") in visits
    row = next(r for r in memory["directory"]["records"].values() if r["name"] == "Angle")
    assert row["classification"] == "unknown" and "Rig code" not in row["fields"]
    assert not result.get("result", {}).get("verification", {}).get("complete")


@pytest.mark.browser
async def test_exhaustion_never_eliminates_the_unread_pages(client, target, observed_site):
    result = await run(client, target, limit=1)
    assert result["status"] == "failed"
    memory, steps = stored(result["id"])
    assert len(steps) == 1 and len(observed_site[1]) == 1
    assert len(memory["directory"]["records"]) == 2
    assert not memory["directory"].get("terminal")
    with transaction() as db:
        assert db.get(Job, result["id"]).execution_state["objective_outcome"]["outcome"] != "verified_complete"


@pytest.mark.browser
async def test_rebuild_only_from_bound_steps_after_real_disconnect(client, target, observed_site, monkeypatch):
    from app.browser import BrowserCrashed
    from app.agent.runner import AgentRunner

    injected = []
    checkpoint = AgentRunner.checkpoint

    async def interrupt(runner, controller):
        await checkpoint(runner, controller)
        if not injected and len(runner.memory.get("directory", {}).get("records", {})) == 2:
            injected.append(True)
            await controller.page.context.browser.close()
            raise BrowserCrashed("Disconnected after durable read")

    monkeypatch.setattr(AgentRunner, "checkpoint", interrupt)
    early = await run(client, target)
    assert injected and early["status"] == "queued"
    identifier = early["id"]
    with transaction() as db:
        task = db.get(AgentTask, identifier)
        saved = deepcopy(task.memory)
        saved["directory"]["records"]["Left"]["classification"] = "match"
        # The checkpoint cannot grant a navigation or stand in for evidence.
        saved["tabs"][0]["url"] = target["base_url"] + "fiber"
        saved["directory"]["records"]["Angle"]["fields"]["Rig code"] = "invented"
        task.memory = saved
    await execute(*claim())
    memory, steps = stored(identifier)
    assert [urlsplit(v["url"]).path for _, v, _ in steps] == ["/copper", "/copper", "/umber", "/fiber"]
    assert len(memory["directory"]["records"]) == 3
    assert memory["directory"]["records"]["Left"]["classification"] == "excluded"
    assert memory["directory"]["records"]["Angle"]["fields"]["Rig code"] == "F9"
    assert len(memory["directory"]["records"]["Angle"]["witnesses"]) == 2
    assert all(method == "GET" for method, path in observed_site[1])


def bind(read, url="https://sample.invalid/"):
    from app.agent.adaptive.observe import _seal, field_offsets

    for row in read["rows"]:
        row["offsets"] = field_offsets(row["role"], row["fields"].items(), row["quote"])
    return _seal(
        dict(version=1, generation=1, total=1, uncertain=[], truncated=False, heading="Rigs", pages=[], **read), url
    )


def record(name="Left", **changes):
    return (
        dict(
            name=name,
            quote=name + " This rig lifts cargo and has no handle.",
            text="This rig lifts cargo and has no handle.",
            fields={},
            role="article",
            truncated=False,
            links=[],
        )
        | changes
    )


def reader():
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy

    return AttributedDirectory(
        compile_request(OBJECTIVE), "https://sample.invalid/", Policy(["sample.invalid"]), max_rows=10, max_bytes=20000
    )


def envelope(index, inventory, url="https://sample.invalid/", *, status=200, at=15, step=None):
    from app.agent.adaptive.inventory import bind_step

    step = step or index._previous[0] + 1
    return bind_step(
        step,
        "local",
        dict(
            url=url,
            visit_id=step,
            evaluator_digest=index.digest,
            inventory=inventory,
            captured_at=at,
            http_status=status,
        ),
    )


def test_missing_http_or_malformed_witness_does_not_qualify():
    index = reader()
    for status in (None, 206, 404, 503):
        attempt = reader()
        attempt.record(1, envelope(attempt, bind({"rows": [record()]}), status=status))
        assert not attempt.state["terminal"] and not attempt.state["records"]
    item = envelope(index, bind({"rows": [record()]}))
    index.record(1, item)
    assert index.state["records"]["Left"]["classification"] == "excluded"
    tampered = deepcopy(item)
    tampered["inventory"]["rows"][0]["name"] = "Another"
    with pytest.raises(ValueError, match="Unbound"):
        index.record(3, tampered)
    with pytest.raises(ValueError, match="Unbound"):
        index.record(4, dict(item, evaluator_digest="0" * 64))
    with pytest.raises(ValueError, match="unobserved"):
        index.issued("https://sample.invalid/unseen")


def test_changed_render_invalidates_old_composition_and_pending_read():
    index = reader()
    addr = "https://sample.invalid/new"
    original = record(text="This rig lifts cargo.", quote="Left This rig lifts cargo.", links=[addr])
    index.record(1, envelope(index, bind({"rows": [original]})))
    assert index.propose({}).url == addr
    index.issued(addr)
    detail = record(
        role="profile", text="It has a handle.", quote="Left It has a handle. Rig code V9", fields={"Rig code": "V9"}
    )
    index.record(2, envelope(index, bind({"rows": [detail]}, addr), addr))
    assert index.state["records"]["Left"]["classification"] == "match"
    index.record(3, envelope(index, bind({"rows": [record("Updated", role="profile")]}, addr), addr))
    assert index.state["records"]["Left"]["classification"] == "unknown"
    assert index.state["records"]["Left"]["missing"]
    assert "unbound_detail" in index.state["issues"]
    assert index.propose({}) is None
    assert len(index.state["records"]) == 1


def test_novelty_and_permission_filtering():
    from app.agent.progress import canonical_url

    index = reader()
    addr = "https://sample.invalid/second"
    original = record(
        text="This rig lifts cargo.", quote="Left This rig lifts cargo.", links=["https://other.invalid/", addr]
    )
    index.record(1, envelope(index, bind({"rows": [original]})))
    assert index.propose({"policy_restrictions": {canonical_url(addr): "denied"}}) is None
    assert index.propose({}).url == addr
    index.issued(addr)
    assert index.propose({}) is None
    with pytest.raises(ValueError, match="retired"):
        index.issued(addr)


def test_properties_are_bound_to_labels_not_adjacent_values():
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy

    spec = compile_request("Find rigs with a handle and a capacity of at least 5 kg.")
    for step, values, wanted in (
        (1, {"Handle": "Yes", "Capacity": "5500 g"}, "match"),
        (2, {"Handle": "Yes", "Ballast": "5500 g"}, "unknown"),
        (3, {"Handle": "No", "Capacity": "5500 g"}, "excluded"),
        (4, {"Handle": "Yes", "Capacity": "2000 g", "Ballast": "10 kg"}, "excluded"),
        (5, {"Handle": "Maybe", "Capacity": "5000 g"}, "unknown"),
        (6, {"Handle": "Yes", "Capacity": "5000 g", "Without": "a handle"}, "unknown"),
    ):
        # These independent measurements have no prior claims. The
        # same-page revision test exercises retained counterevidence.
        index = AttributedDirectory(
            spec, "https://sample.invalid/", Policy(["sample.invalid"]), max_rows=10, max_bytes=100000
        )
        fields = {"Entry": "Left", "Description": "This is a rig.", **values}
        quote = " ".join(fields.values())
        item = record(role="row", quote=quote, text=quote[len("Left ") :], fields=fields)
        index.record(step, envelope(index, bind({"rows": [item]}), step=step))
        row = index.state["records"]["Left"]
        assert row["classification"] == wanted, step
        (witness,) = row["witnesses"]
        assert witness["step_id"] == step
        for ref in row["decision"]["citations"]:
            assert ref in {x["reference"] for x in witness["spans"]}


def test_fields_cannot_supply_an_unrelated_qualification():
    steps = reader()
    item = record(
        role="row",
        text="This is a rig. Lift cargo A handle",
        quote="Left This is a rig. Lift cargo A handle",
        fields={"Entry": "Left", "Description": "This is a rig.", "Project title": "Lift cargo", "Caption": "A handle"},
    )
    steps.record(1, envelope(steps, bind({"rows": [item]})))
    assert steps.state["records"]["Left"]["classification"] == "unknown"


@pytest.mark.browser
async def test_checkpoint_at_limit_does_not_trigger_another_read(client, target, observed_site, monkeypatch):
    from app.browser import BrowserCrashed
    from app.agent.runner import AgentRunner

    interrupted = []
    checkpoint = AgentRunner.checkpoint

    async def cut(runner, controller):
        await checkpoint(runner, controller)
        if runner.memory.get("directory", {}).get("records") and not interrupted:
            interrupted.append(True)
            await controller.page.context.browser.close()
            raise BrowserCrashed("Connection closed at limit")

    monkeypatch.setattr(AgentRunner, "checkpoint", cut)
    result = await run(client, target, limit=1)
    assert result["status"] == "queued"
    await execute(*claim())
    assert observed_site[1] == [("GET", "/copper")]


@pytest.mark.browser
async def test_private_information_never_reaches_history(client, target, observed_site, monkeypatch):
    import json
    from app.db import PageVisit
    from app.agent.runner import AgentRunner

    calls = []

    async def screen(self, page):
        calls.append(True)
        return "unexpected"

    monkeypatch.setattr(AgentRunner, "screenshot", screen)
    pages, _ = observed_site
    pages["/copper"] = (
        "<title>Phone: ALPHA-MARKER</title><main><h1>Private phone: ALPHA-MARKER</h1><article><h2>Top</h2><p>Private phone: ALPHA-MARKER</p></article></main>"
    )
    config = client.get("/api/websites/" + target["id"]).json()
    changes = {k: config[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    changes.update(authorized=True)
    changes["configuration"]["screenshots"] = True
    assert client.patch("/api/websites/" + target["id"], json=changes).status_code == 200
    result = await run(client, target)
    memory, steps = stored(result["id"])
    with transaction() as db:
        history = db.scalar(select(PageVisit).where(PageVisit.job_id == result["id"]))
        assert history is not None
        assert "ALPHA-MARKER" not in json.dumps([result, memory, steps, history.page_title])
    assert calls == []


@pytest.mark.browser
@pytest.mark.parametrize("mutate", ["none", "link", "text"])
async def test_assisted_review_is_specific_to_the_render(client, target, observed_site, monkeypatch, mutate):
    import asyncio
    from app.agent.controller import Controller
    from app.agent.runner import AgentRunner

    cfg = dict(website_id=target["id"], objective=OBJECTIVE, mode="assisted", max_steps=2, adaptive=True)
    created = client.post("/api/agent/tasks", json=cfg)
    assert created.status_code == 201, created.text
    identifier = created.json()["id"]
    captures = []
    views = []

    async def screen(self, page):
        captures.append(True)
        return "unexpected"

    original = Controller.observe

    async def probe(controller, **options):
        if len(views) == 1:
            if mutate == "link":
                await controller.page.locator("nav a").evaluate("(a)=>a.href='/fiber'")
            if mutate == "text":
                await controller.page.locator("article p").last.evaluate("(p)=>p.textContent='No statement.'")
        views.append(options.get("structure"))
        return await original(controller, **options)

    monkeypatch.setattr(AgentRunner, "screenshot", screen)
    monkeypatch.setattr(Controller, "observe", probe)
    execution = asyncio.create_task(execute(*claim()))
    approvals = []
    try:
        async with asyncio.timeout(30):
            while not execution.done():
                await asyncio.sleep(0.08)
                pending = client.get("/api/agent/tasks/" + identifier).json().get("pending_step_id")
                if not pending or pending in approvals:
                    continue
                response = client.post(
                    f"/api/agent/tasks/{identifier}/review", json={"step_id": pending, "approved": not approvals}
                )
                assert response.status_code == 200, response.text
                approvals.append(pending)
            await execution
    finally:
        if not execution.done():
            execution.cancel()
            await asyncio.gather(execution, return_exceptions=True)
    assert approvals
    assert not captures and set(views) == {"adaptive"}
    assert observed_site[1] == [("GET", "/copper")] + ([("GET", "/umber")] if mutate == "none" else [])


def test_an_unobserved_step_or_modified_receipt_cannot_replace_a_response():
    from app.agent.adaptive.inventory import Sheet

    index = reader()
    item = envelope(index, bind({"rows": [record()]}))
    for change in (dict(captured_at=item["captured_at"] + 10), dict(http_status=301), dict(visit_id=999)):
        with pytest.raises(ValueError):
            Sheet.from_step(1, item | change, index.digest)
    with pytest.raises(ValueError):
        Sheet.from_step(2, item, index.digest)


@pytest.mark.parametrize("kind", ["repeated", "clipped", "error"])
def test_incomplete_and_repeated_indices_cannot_supply_endless_pagination(kind):
    from app.agent.adaptive.observe import _seal

    index = reader()
    source = "https://sample.invalid/"
    for i in range(1, 3):
        next_url = "https://sample.invalid/page" + str(i + 1)
        read = _seal(
            dict(
                version=1,
                generation=i,
                total=None,
                uncertain=["scan_limit"] if kind == "clipped" else [],
                truncated=kind == "clipped",
                heading="Rigs",
                pages=[next_url],
                rows=[] if kind == "error" else [record(offsets={})],
            ),
            source,
        )
        index.record(i, envelope(index, read, source))
        if i == 1 and kind == "repeated":
            assert index.propose({}).url == next_url
            index.issued(next_url)
            source = next_url
        else:
            break
    assert index.propose({}) is None
    assert index.state["issues"] and not index.state["terminal"]
    if kind == "clipped":
        assert all(r["classification"] == "unknown" for r in index.state["records"].values())


def test_repeated_value_belongs_to_its_cell():
    index = reader()
    fields = {
        "Subject": "Left",
        "Description": "This rig lifts cargo and has a handle. Left has code X6",
        "Rig code": "X6",
    }
    quote = " ".join(fields.values())
    item = record(role="row", quote=quote, text=quote[5:], fields=fields)
    index.record(1, envelope(index, bind({"rows": [item]})))
    row = index.state["records"]["Left"]
    (witness,) = row["witnesses"]
    (code,) = [x for x in witness["spans"] if x["label"] == "Rig code"]
    assert code["start"] == quote.rindex("X6")
    assert code["end"] == len(quote)


@pytest.mark.parametrize(
    ("header", "sentence", "wanted"),
    [
        ("Current capabilities", "We transmit pulses.", "match"),
        ("Former capabilities", "We transmit pulses.", "unknown"),
        ("False assertions", "We transmit pulses.", "unknown"),
        ("What suppliers do", "We transmit pulses.", "unknown"),
        ("Other parties", "We transmit pulses.", "unknown"),
        ("Width", "not 10 cm", "unknown"),
        ("Width", "10 cm", "match"),
    ],
)
def test_field_header_limits_what_the_value_asserts(header, sentence, wanted):
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy

    task = "List all relays " + ("with width at most 12 cm." if header == "Width" else "that transmit pulses.")
    index = AttributedDirectory(
        compile_request(task), "https://sample.invalid/", Policy(["sample.invalid"]), max_rows=10, max_bytes=100000
    )
    fields = {"Name": "Left", "Description": "We are a relay.", header: sentence}
    quote = " ".join(fields.values())
    item = record(role="row", quote=quote, text=quote[5:], fields=fields)
    index.record(1, envelope(index, bind({"rows": [item]})))
    assert index.state["records"]["Left"]["classification"] == wanted


def test_rerendered_opposition_is_kept_and_stale_claims_cannot_win():
    index = reader()
    index.record(1, envelope(index, bind({"rows": [record()]})))
    opposite = record(
        quote="Left This rig lifts cargo and has a handle.", text="This rig lifts cargo and has a handle."
    )
    index.record(2, envelope(index, bind({"rows": [opposite]}), at=19))
    row = index.state["records"]["Left"]
    assert row["classification"] == "unknown"
    assert row["limitation"] == "changed_evidence"
    assert {item["step_id"] for item in row["witnesses"]} == {1, 2}
    with pytest.raises(ValueError):
        index.record(3, envelope(index, bind({"rows": [record()]}), at=17))


@pytest.mark.parametrize("header", ["Rejected claims", "Statements known to be wrong"])
def test_complex_column_context_must_be_resolved(header):
    index = reader()
    fields = {"Name": "Left", header: "This rig lifts cargo and has a handle."}
    quote = " ".join(fields.values())
    item = record(role="row", quote=quote, text=quote[5:], fields=fields)
    index.record(1, envelope(index, bind({"rows": [item]})))
    assert index.state["records"]["Left"]["classification"] == "unknown"


@pytest.mark.browser
@pytest.mark.parametrize(
    "markup",
    [
        "<main><iframe src='/fiber'></iframe></main>",
        "<main><script>location.href='/fiber'</script></main>",
    ],
)
async def test_only_requested_documents_are_opened(client, target, observed_site, markup):
    pages, visits = observed_site
    pages["/copper"] = markup
    result = await run(client, target, limit=1)
    assert result["status"] == "failed"
    assert visits == [("GET", "/copper")]


def test_repeated_page_with_a_new_observation_edge():
    from app.agent.adaptive.observe import _seal

    index = reader()
    url = "https://sample.invalid/"
    next_page = url + "page"
    detail = url + "detail"
    for i, links in ((1, []), (2, [detail])):
        item = record(text="This rig lifts cargo.", quote="Left This rig lifts cargo.", links=links, offsets={})
        read = _seal(
            dict(
                version=1,
                generation=i,
                total=None,
                uncertain=[],
                truncated=False,
                heading="Rigs",
                pages=[next_page + ("" if i == 1 else "3")],
                rows=[item],
            ),
            url,
        )
        index.record(i, envelope(index, read, url))
        if i == 1:
            index.issued(next_page)
            url = next_page
    assert index.propose({}).url == detail
    assert not index.state["terminal"]
