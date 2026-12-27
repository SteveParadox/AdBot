"""An optional sampling policy can change reading order. Nothing else."""

from collections import Counter
import json

import pytest
from starlette.responses import HTMLResponse
from starlette.routing import Route

from app.config import settings
from app.db import AgentTask, Job, transaction
from app.jobs import claim
from app.worker import execute

from test_adaptive_inventory import fixture_server, observed_site  # noqa: F401

OBJECTIVE = "Find all meters with width at most 12 cm."


def submit(client, target, **kw):
    options = dict(
        website_id=target["id"],
        objective=OBJECTIVE,
        adaptive=True,
        adaptive_learning=True,
        max_steps=18,
        mode="autonomous",
    )
    return client.post("/api/agent/tasks", json=options | kw)


def test_separate_deployment_and_task_switches(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    assert submit(client, target).status_code == 403
    monkeypatch.setattr(settings(), "adaptive_learning", True)
    assert submit(client, target, adaptive=False).status_code == 422
    assert submit(client, target, adaptive_learning="true").status_code == 422
    assert submit(client, target, adaptive_learning=False).status_code == 201


@pytest.mark.browser
async def test_small_job_stays_direct(client, target, observed_site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings(), "adaptive_learning", True)
    req = submit(client, target, objective="Find all rigs that lift cargo and have a handle.")
    assert req.status_code == 201, req.text
    await execute(*claim())
    value = client.get("/api/agent/tasks/" + req.json()["id"]).json()
    assert value["learning"]["reason"] == "small"
    assert value["learning"]["support"] == 0
    assert value["model_calls"] == 0
    assert len(observed_site[1]) == 3


def entry(i):
    # Qualification is only available from the linked, entity-specific field.
    narrow = i % 2 == 1
    name = f"Ring {i}"
    words = "pale umber slim" if narrow else "bright orange solid"
    return name, f"This meter has a {words} frame.", 10 if narrow else 15


@pytest.fixture
def large(client, target, observed_site, monkeypatch):  # noqa: F811
    from app.fixture import app

    monkeypatch.setattr(settings(), "adaptive_learning", True)
    pages, visits = observed_site
    rows = []
    for i in range(200):
        name, summary, width = entry(i)
        rows.append(f'<article><h2><a href="/card/{i}">{name}</a></h2><p>{summary}</p></article>')
        pages[f"/card/{i}"] = f"<main><h1>{name}</h1><dl><dt>Width</dt><dd>{width} cm</dd></dl></main>"
    pages["/copper"] = f"<main><h1>Meters</h1><p>{len(rows)} records</p>{''.join(rows)}</main>"

    async def serve(request):
        visits.append((request.method, request.url.path))
        return HTMLResponse(pages[request.url.path])

    monkeypatch.setattr(app.router, "routes", [Route("/card/{i:int}", serve)] + app.router.routes)
    changes = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    changes.update(base_url=target["base_url"] + "copper", authorized=True)
    changes["configuration"] = {
        **target["configuration"],
        "max_pages": 24,
        "max_duration_seconds": 180,
        "screenshots": False,
    }
    assert client.patch("/api/websites/" + target["id"], json=changes).status_code == 200
    return pages, visits


@pytest.mark.browser
async def test_browser_learns_from_fields_and_keeps_the_unread_inventory(client, target, large):
    req = submit(client, target)
    assert req.status_code == 201, req.text
    identifier = req.json()["id"]
    await execute(*claim())
    value = client.get("/api/agent/tasks/" + identifier).json()
    assert value["model_calls"] == 0
    study = value["learning"]
    with transaction() as db:
        timing = db.get(Job, identifier).execution_state["reading_experiment"].get("forecast")
    assert study["support"] >= 6 and study["ranked"] >= 2, str([study, timing])
    assert study["positive"] + study["negative"] == study["support"]
    assert study["controls"] >= 1
    assert study["read_checks"] == 17
    assert study["mode"] == "ranking"
    assert "Ring" not in json.dumps(study)
    assert "reading_experiment" not in value["execution_state"]
    assert len(large[1]) == 18
    assert len(set(large[1])) == 18
    with transaction() as db:
        memory = db.get(AgentTask, identifier).memory
        records = memory["directory"]["records"]
        assert len(records) == 200
        balance = Counter(r["classification"] for r in records.values())
        assert balance["unknown"] == 183
        assert balance["match"] > 0 and balance["excluded"] > 0
        assert not value["result"].get("verification", {}).get("complete")
        ledger = db.get(Job, identifier).execution_state["reading_experiment"]
        assert "Ring" not in json.dumps(ledger)
        assert "coefficients" not in json.dumps(memory)
        assert len(ledger["observations"]) == 17
        assert all(r["verifier"] and r["references"] for r in ledger["observations"])


@pytest.mark.parametrize(
    "listing",
    [
        "This meter is not a meter.",
        "This is a meter but it is not actually a meter.",
        "This meter will be introduced next year.",
        "This meter is 18 cm wide.",
        "This meter exceeds 12 cm in width.",
        "This meter is over 12 cm wide.",
        "This meter no longer functions as a meter.",
        "This is a meter. It is not a meter.",
        "This meter weighs 3 kg. Width is for the container.",
        "This meter was discontinued.",
    ],
)
def test_a_typed_cell_does_not_erase_a_conflicting_or_unresolved_claim(listing):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request(OBJECTIVE)
    initial = Passage(
        subject="Zed", source="https://local.invalid/", step=1, text=listing, heading="Meters", observed_at=1
    )
    detail = Passage(
        subject="Zed",
        source="https://local.invalid/x",
        step=2,
        text="10 cm",
        label="Width",
        role="field",
        heading="Zed",
        observed_at=2,
    )
    outcome = resolve(spec, "Zed", [initial, detail], now=2)
    assert outcome.decision.status != Status.SUPPORTED


@pytest.mark.parametrize("change", ["cancel", "pause", "stop", "owner", "authority", "settings", "clock", "claim"])
def test_partial_selection_checkpoint_must_reacquire_authority(client, target, monkeypatch, change):
    from app.agent.adaptive import priority, samples
    from app.agent.adaptive.inventory import open_inventory
    from app.agent.runner import AgentRunner
    from app.db import AutomationControl, Website
    from copy import deepcopy
    import time

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    monkeypatch.setattr(settings(), "adaptive_learning", True)
    identifier = submit(client, target).json()["id"]
    worker = AgentRunner(*claim())
    book = open_inventory(worker)
    with transaction() as db:
        job = db.get(Job, identifier)
        prior = priority.previous(job, worker)
        worker.pending_priority = (
            prior,
            book,
            {
                "mode": "sampling",
                "reason": "pilot",
                "elapsed_us": 0,
                "observations": [],
                "selections": [],
            },
        )
        if change == "cancel":
            job.cancel_requested = True
        if change == "pause":
            job.pause_requested = True
        if change == "stop":
            db.merge(AutomationControl(id=1, policy={"emergency_stop": True}))
        if change == "owner":
            db.get(Website, job.website_id).owner = "somebody-else"
        if change == "authority":
            db.get(Website, job.website_id).allowed_domains = ["elsewhere.invalid"]
        if change == "settings":
            monkeypatch.setattr(settings(), "adaptive_learning", False)
        if change in ("claim", "clock"):
            if change == "clock":
                job.lease_until = worker.deadline + 15
            end = worker.deadline if change == "clock" else job.lease_until
            confirm = samples.confirm

            def slow(*args):
                result = confirm(*args)
                monkeypatch.setattr(time, "time", lambda: end + 1)
                return result

            monkeypatch.setattr(samples, "confirm", slow)

    with pytest.raises((PermissionError, TimeoutError, InterruptedError, ValueError, RuntimeError)):
        with transaction() as db:
            worker._write_checkpoint(db, deepcopy(worker.memory), None)
    with transaction() as db:
        assert "reading_experiment" not in db.get(Job, identifier).execution_state


@pytest.mark.parametrize("linked", (True, False))
@pytest.mark.parametrize(
    "text, expected",
    [
        ("This rig is 18 cm wide.", False),
        ("This rig exceeds 15 cm in width.", False),
        ("This rig was discontinued.", False),
        ("This rig has been discontinued.", False),
        ("This rig is an imaginary item.", False),
        ("This rig exists only in an archive.", False),
        ("This rig will be introduced next year.", False),
        ("This rig is not a rig.", False),
        ("This rig has a varnished base.", True),
    ],
)
def test_even_prose_in_a_cell_can_invalidate_a_measured_result(linked, text, expected):
    from app.agent.adaptive.delivery import assemble
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy
    from test_adaptive_inventory import bind, envelope, record

    base = "https://sample.invalid/"
    detail = base + "record"
    spec = compile_request("Find all rigs with width at most 12 cm.")
    book = AttributedDirectory(spec, base, Policy(["sample.invalid"]), max_rows=10, max_bytes=100000)
    fields = {"Entry": "Left", "Remarks": text}
    if not linked:
        fields["Width"] = "10 cm"
    quote = " ".join(fields.values())
    item = record(role="row", quote=quote, text=quote[len("Left ") :], fields=fields, links=[detail] if linked else [])
    book.record(1, envelope(book, bind({"rows": [item]}), step=1))
    if linked and book.available({}):
        book.issued(detail)
        item = record(role="profile", quote="Left Width 10 cm", text="", fields={"Width": "10 cm"})
        book.record(2, envelope(book, bind({"rows": [item]}, detail), detail, step=2))
    output = assemble(spec, book.state)
    assert (book.state["records"]["Left"]["classification"] == "match") is expected
    if not expected:
        assert not output["verification"]["complete"]


@pytest.mark.parametrize(
    "sentence",
    [
        "This meter records a reading every day.",
        "This meter prints a short report.",
        "This meter rests on a steel base.",
        "This meter signals a valve.",
    ],
)
def test_singular_subject_with_inflected_present_predicate(sentence):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.requirements import compile_request

    source = Passage(
        subject="Left", source="https://sample.invalid/", heading="Meters", text=sentence, step=1, observed_at=1
    )
    detail = Passage(
        subject="Left",
        source="https://sample.invalid/a",
        heading="Left",
        text="12 cm",
        step=2,
        observed_at=2,
        label="Width",
        role="field",
    )
    assert resolve(compile_request(OBJECTIVE), "Left", [source, detail], now=2).decision.status == Status.SUPPORTED


@pytest.mark.parametrize(
    "sentence",
    [
        "This meter is fictional.",
        "This meter is a fictional item.",
        "This meter has just been abandoned.",
        "This meter does not exist.",
        "This meter is only a sketch.",
        "This meter carries unreliable measurements.",
        "This meter has been discontinued.",
        "This meter exists only in old designs.",
    ],
)
def test_no_training_authority_from_a_questionable_predicate(sentence):
    from app.agent.adaptive.samples import unqualified
    from app.agent.adaptive.requirements import compile_request
    from types import SimpleNamespace

    source = SimpleNamespace(read={"heading": "Meters"})
    assert not unqualified(compile_request(OBJECTIVE), source, {"fields": {}, "text": sentence})


@pytest.mark.parametrize("extra_field", [False, True])
@pytest.mark.parametrize(
    "request_text, description, expected",
    [
        ("Find all rigs that are blue.", "This rig is blue.", True),
        ("Find all light rigs.", "This rig is light.", True),
        ("Find all rigs.", "This rig is not a rig.", False),
        ("Find all rigs.", "This rig has been discontinued.", False),
        ("Find all rigs.", "This rig was discontinued.", False),
        ("Find all rigs.", "This rig will be introduced next month.", False),
        ("Find all rigs.", "This rig is only a drawing.", False),
        ("Find all rigs.", "This is a rig.", True),
    ],
)
def test_unrelated_measurement_does_not_change_identity(request_text, description, expected, extra_field):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.requirements import compile_request

    parts = [
        Passage(
            subject="Left", source="https://sample.invalid/", heading="Rigs", text=description, step=1, observed_at=1
        )
    ]
    if extra_field:
        parts.append(
            Passage(
                subject="Left",
                source="https://sample.invalid/x",
                heading="Left",
                text="5 m",
                step=2,
                observed_at=2,
                label="Length",
                role="field",
            )
        )
    assessment = resolve(compile_request(request_text), "Left", parts, now=2)
    assert (assessment.decision.status == Status.SUPPORTED) is expected


def test_live_ranking_stops_after_shift_without_rewriting_checked_results(monkeypatch):
    """A causal replay. The next linked field is computed only after selection."""
    from app.agent.adaptive import learning, priority, samples
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.logic import fingerprint
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy
    from test_adaptive_inventory import bind, envelope, record

    base = "https://sample.invalid/"
    spec = compile_request("Find all rigs with width at most 12 cm.")
    book = AttributedDirectory(spec, base, Policy(["sample.invalid"]), max_rows=512, max_bytes=2_000_000)
    scope = learning.Cohort("test", "first", "local", spec.identity, fingerprint({}))
    rows = []
    for i in range(200):
        name = f"Item {i}"
        summary = f"This rig has a {'rust red' if i % 2 else 'pale green'} cover."
        rows.append(record(name=name, text=summary, quote=f"{name} {summary}", links=[base + str(i)]))
    from app.agent.adaptive.observe import _seal, field_offsets

    for row in rows:
        row["offsets"] = field_offsets(row["role"], row["fields"].items(), row["quote"])
    opening = _seal(
        dict(
            rows=rows, version=1, generation=1, total=len(rows), uncertain=[], truncated=False, heading="Rigs", pages=[]
        ),
        base,
    )
    book.record(1, envelope(book, opening, at=1, step=1))
    state = dict(mode="direct", reason="unavailable", observations=[], selections=[], elapsed_us=0)
    book._active_read_us = (700_000,) * 12
    calls = []
    original = samples.observation

    def measure(*args):
        calls.append(args[3].digest)
        return original(*args)

    monkeypatch.setattr(samples, "observation", measure)
    for i in range(20):
        now = i + 1
        selected = priority.advise(scope, book, state, book.available({}), step=now, now=now, capacity=20 - i)
        state["elapsed_us"] += 2500
        if not selected:
            break
        book.issued(selected.url)
        subject = selected.subject
        label = int(subject.split()[-1]) % 2 == 1
        width = "10 cm" if label == (i < 10) else "15 cm"
        detail = record(
            name=subject, text="", role="profile", fields={"Width": width}, quote=f"{subject} Width {width}"
        )
        observed = bind({"rows": [detail]}, selected.url)
        book.record(now + 1, envelope(book, observed, selected.url, step=now + 1, at=now + 1))
    assert state["mode"] == "demoted" and state["reason"] == "adverse_ordering"
    assert len(calls) == len(set(calls)) == len(state["observations"])
    assert len(state["affected"]) >= 3 and state["revision"]
    assert len(book.state["records"]) == 200
    assert all(s["verifier"] and s["references"] for s in state["observations"])
    assert len(book.available({})) == 200 - len(calls)
    assert any(r["classification"] == "match" for r in book.state["records"].values())
    assert all(r["classification"] == "unknown" for r in book.state["records"].values() if len(r["witnesses"]) == 1)


def test_operator_counts_do_not_follow_a_changed_task_or_evaluator():
    from app.agent.adaptive import priority
    from app.agent.adaptive.logic import fingerprint
    from types import SimpleNamespace
    from app.api_support import output

    task = SimpleNamespace(options={"adaptive_learning": True})
    job = Job(
        id="local",
        website_id="web",
        owner="reader",
        payload_hash=fingerprint("input"),
        snapshot={"evaluator_digest": fingerprint("evaluator")},
        started_at=1,
        execution_state={},
    )
    scope = priority._context(job, job.snapshot["evaluator_digest"])
    history = dict(
        mode="ranking",
        reason="expected_gain",
        elapsed_us=1,
        selections=[],
        observations=[dict(type="sample", value="match", references=["test-only-private-evidence"])],
    )
    job.execution_state = {"reading_experiment": dict(history, seal=priority._seal(scope, history))}
    details = priority.presentation(job, task)
    assert details["learning"]["support"] == details["learning"]["positive"] == 1
    assert "test-only-private-evidence" not in str(details)
    assert "reading_experiment" not in output(job)["execution_state"]
    for field in ("website_id", "owner", "id", "payload_hash", "snapshot"):
        previous = getattr(job, field)
        setattr(job, field, {"evaluator_digest": fingerprint("another")} if field == "snapshot" else "different")
        assert not priority.presentation(job, task)
        setattr(job, field, previous)
    history["observations"][0]["value"] = "nonmatch"
    assert not priority.presentation(job, task)


def test_cost_after_restart_needs_measured_durations():
    from app.agent.adaptive.priority import _direct_cost
    from types import SimpleNamespace

    book = SimpleNamespace()
    assert _direct_cost(book) == 0
    book._read_times_us = [29, 31, 500]
    assert _direct_cost(book) == 31
    book._active_read_us = (120, 155, 170)
    assert _direct_cost(book) == 155


@pytest.mark.parametrize(
    "question,key",
    [
        ("Find all relays with a power rating of at least 13 W.", "power rating"),
        ("List all relays whose power rating is at least 13 W.", "power rating"),
        ("List all relays with the power rating at least 13 W.", "power rating"),
        ("Find all relays with input power at least 13 W.", "input power"),
        ("Find all relays with a ratio of input to output of at least 13 W.", "ratio of input to output"),
    ],
)
def test_training_compares_whole_measured_noun_phrase(question, key):
    from app.agent.adaptive import samples
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request(question)
    filters = samples.requirements(spec)
    assert len(filters) == 1
    node = filters[0][0]

    def field(name, value="13 W"):
        return samples.measure(filters, dict(text="", fields={name: value}, truncated=False))

    assert field(key.upper()) == {node: True}
    assert field(key, "12 W") == {node: False}
    assert field(key, "13 mW") is None
    assert field(key, "13 W or more") is None
    assert field("replacement " + key) is None
    assert field(key.split()[-1]) is None
    assert field(key + " change") is None


@pytest.mark.parametrize(
    "suffix,expected",
    [
        ("A guard holds the rotor.", True),
        ("The handle has a central hinge.", True),
        ("A flap covers the lens.", True),
        ("It is only an illustration.", False),
        ("The meter is only an illustration.", False),
        ("The item was withdrawn.", False),
        ("The handle has a width limit.", False),
        ("The handle has a 20 cm width.", False),
        ("The handle has no bearing.", False),
        ("The handle might have a key.", False),
        ("The latch has never been checked.", False),
        ("The guard has a lever if installed.", False),
        ("An entry has a false description.", False),
        ("The guard has a lever. It has been withdrawn.", False),
        ("Use the first listing.", False),
        ("The plate has a slot?", False),
        ("The value is hypothetical.", False),
        ("A guard covers the other meter.", False),
    ],
)
def test_eligibility_for_a_linked_comparison_keeps_the_context(suffix, expected):
    from app.agent.adaptive.samples import unqualified
    from app.agent.adaptive.requirements import compile_request
    from types import SimpleNamespace

    source = SimpleNamespace(read={"heading": "Meters"})
    spec = compile_request("Find all meters whose width is at least 3 cm.")
    listing = {"fields": {}, "text": "The meter has a panel and has a green cover. " + suffix}
    assert unqualified(spec, source, listing) is expected


@pytest.mark.parametrize("width,eligible", [("10", True), ("31", False)])
def test_compound_summary_does_not_supply_the_numeric_label(width, eligible):
    from app.agent.adaptive import learning, samples
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.logic import fingerprint
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy
    from test_adaptive_inventory import bind, envelope, record

    base = "https://sample.invalid/"
    spec = compile_request("Find all rigs whose width is at most 12 cm.")
    book = AttributedDirectory(spec, base, Policy(["sample.invalid"]), max_rows=16, max_bytes=2_000_000)
    scope = learning.Cohort("test", "first", "local", spec.identity, fingerprint({}))
    detail = base + "1"
    blurb = "This rig has a red cover and has a round dial. The handle has a central hinge."
    row = record(name="Left", text=blurb, quote=f"Left {blurb}", links=[detail])
    book.record(1, envelope(book, bind({"rows": [row]}, base), at=1, step=1))
    item = book.items["Left"]
    card = samples.summary("Left", item)
    filters = samples.requirements(spec)
    assert card
    assert samples.observation(scope, spec, filters, card, item, book.state["records"]["Left"], 1) is None
    book.issued(detail)
    field = record(name="Left", text="", role="profile", fields={"Width": width + " cm"},
                   quote=f"Left Width {width} cm")
    observed = bind({"rows": [field]}, detail)
    book.record(2, envelope(book, observed, detail, step=2, at=2))
    proof = samples.observation(scope, spec, filters, card, book.items["Left"], book.state["records"]["Left"], 2)
    assert proof and proof.positive is eligible and proof.subtask == "observed_fields"
    assert proof.references and proof.at == 2


@pytest.mark.parametrize(
    "line,expected",
    [
        ("The linked page describes an unrelated product.", False),
        ("The linked record refers to another item.", False),
        ("The source is for a different unit.", False),
        ("The profile is not about this one.", False),
        ("The linked page describes this very item.", True),
        ("The case has a different finish.", True),
        ("A frame holds the motor.", True),
    ],
)
def test_disputed_source_identity_cannot_ground_a_linked_literal(line, expected):
    from app.agent.adaptive.evidence import Passage
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request("Find all mills with a height of at least 13 cm.")
    base = "https://sample.invalid/"
    observation = Passage(
        subject="East", source=base, heading="Mills", text="This mill has a green hood. " + line, step=1, observed_at=1
    )
    profile = Passage(
        subject="East", source=base + "east", heading="East", text="13 cm", step=2,
        observed_at=2, label="Height", role="field",
    )
    result = resolve(spec, "East", [observation, profile], now=2)
    assert (result.decision.status == Status.SUPPORTED) is expected


@pytest.mark.parametrize("value", ["10", "15"])
@pytest.mark.parametrize(
    "line,safe",
    [
        ("The linked record measures the shipping crate.", False),
        ("The record measures a separate unit.", False),
        ("The linked record measures the other item.", False),
        ("The profile represents a surrounding case.", False),
        ("The measurement describes the shipping crate.", False),
        ("The measurement is for the shipping crate.", False),
        ("The reported value is for the case.", False),
        ("The field describes the base.", False),
        ("The height refers to its cover.", False),
        ("The measurement is for East.", True),
        ("The value is for this drum.", True),
        ("The page describes the base of the same item.", False),
        ("The record measures the handle on this item.", False),
        ("The attached profile reports the dimensions of packaging.", False),
        ("The secondary source describes the holder.", False),
        ("The actual height exceeds twelve centimeters.", False),
        ("The reported height is over 19 feet.", False),
        ("The height is 32.", False),
        ("The linked record measures the same item.", True),
        ("The page measures this drum.", True),
        ("The page measures East.", True),
        ("The guard has a separate handle.", True),
        ("The guard has a mass of 13 ounces.", True),
    ],
)
def test_no_eligibility_or_automatic_exclusion_from_a_disputed_field(line, value, safe):
    from app.agent.adaptive import learning, samples
    from app.agent.adaptive.inventory import AttributedDirectory
    from app.agent.adaptive.logic import fingerprint
    from app.agent.adaptive.requirements import compile_request
    from app.security import Policy
    from test_adaptive_inventory import envelope, record

    base = "https://sample.invalid/"
    detail = base + "1"
    spec = compile_request("Find all drums whose height is at most 12 cm.")
    book = AttributedDirectory(spec, base, Policy(["sample.invalid"]), max_rows=10, max_bytes=100000)
    text = "This drum has a hinged lid. " + line
    row = record(name="East", text=text, quote="East " + text, links=[detail])
    from app.agent.adaptive.observe import _seal, field_offsets

    def named(item, heading, address):
        item["offsets"] = field_offsets(item["role"], item["fields"].items(), item["quote"])
        data = dict(rows=[item], version=1, generation=1, total=1, uncertain=[], truncated=False, heading=heading, pages=[])
        return _seal(data, address)

    sheet = named(row, "Drums", base)
    book.record(1, envelope(book, sheet, at=1, step=1))
    book.issued(detail)
    field = record(
        name="East", text="", role="profile", fields={"Height": value + " cm"},
        quote="East Height " + value + " cm"
    )
    page = named(field, "East", detail)
    book.record(2, envelope(book, page, detail, step=2, at=2))
    parts = book.items["East"]
    current = book.state["records"]["East"]
    scope = learning.Cohort("a", "b", "c", spec.identity, fingerprint({}))
    card = samples.summary("East", parts)
    proof = samples.observation(scope, spec, samples.requirements(spec), card, parts, current, 2)
    if safe:
        assert current["classification"] == ("match" if value == "10" else "excluded")
        if "same item" in line:
            assert proof and proof.positive is (value == "10")
    else:
        assert current["classification"] == "unknown"
        assert proof is None


@pytest.mark.browser
async def test_no_training_or_membership_from_only_the_catalog_heading(client, target, large):
    pages, _ = large
    pages["/copper"] = pages["/copper"].replace("This meter has", "The handle has")
    req = submit(client, target)
    assert req.status_code == 201
    identifier = req.json()["id"]
    await execute(*claim())
    value = client.get("/api/agent/tasks/" + identifier).json()
    study = value["learning"]
    assert study["support"] == 0 and study["ranked"] == 0
    assert study["mode"] == "demoted"
    with transaction() as db:
        records = db.get(AgentTask, identifier).memory["directory"]["records"]
        assert not any(r["classification"] == "match" for r in records.values())
        assert not value["result"].get("verification", {}).get("complete")
    assert study["reason"] == "missing_membership"
