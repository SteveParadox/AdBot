"""Objective binding from request to durable plan, without a provider or implicit grants."""

from copy import deepcopy

import pytest

from app.config import settings
from app.db import AgentTask, transaction
from conftest import OTHER_AUTH
from test_browser import fixture_server  # noqa: F401


def test_request_roles_survive_preview_admission_restore_and_reload(client, target, monkeypatch):
    from app.agent import planning, routing

    def unexpected(*args, **kwargs):
        pytest.fail("Legacy category routing decided an adaptive task")

    monkeypatch.setattr(routing, "directory_intent", unexpected)
    monkeypatch.setitem(settings().__dict__, "adaptive_intelligence", True)
    objective = (
        "List all prisms with either a circular or square base and no cracks. "
        "Prefer green glass. Show the serial number and weight."
    )
    request = dict(website_id=target["id"], objective=objective, adaptive=True, mode="autonomous")
    preview = client.post("/api/agent/preview", json=request)
    assert preview.status_code == 200, preview.text
    specification = preview.json()["specification"]
    definition = specification["evaluator"]
    assert definition["instruction"] == objective and definition["revision"] == 1
    assert specification["permissions"] == {"form_input": False, "read_search": False, "downloads": False}
    assert definition["roles"] == {
        "mandatory": ["prisms", "either a circular or square base", "no cracks"],
        "coverage": ["all"],
        "optional": ["Prefer green glass"],
        "fields": ["serial number", "weight"],
    }
    accepted = client.post("/api/agent/tasks", json=request, headers={"Idempotency-Key": "first"})
    assert accepted.status_code == 201, accepted.text
    identifier = accepted.json()["id"]
    reread = client.get(f"/api/agent/tasks/{identifier}").json()
    assert reread["planning"]["specification"]["evaluator"] == definition
    assert client.get(f"/api/agent/tasks/{identifier}", headers=OTHER_AUTH).status_code == 404
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        plan = deepcopy(task.memory["planning"])
        planning.restore_contract(plan, specification, 10)
        assert plan["specification"]["evaluator"] == definition
        plan["specification"]["evaluator"]["roles"]["mandatory"].pop()
        with pytest.raises(ValueError, match="evaluator"):
            planning.restore_contract(plan, specification, 10)


def test_disabled_or_overbroad_scopes_cannot_fall_back(client, target, monkeypatch):
    request = dict(website_id=target["id"], objective="Find entries with both proofs.", adaptive=True)
    for endpoint in ("preview", "tasks"):
        assert client.post(f"/api/agent/{endpoint}", json=request).status_code == 403
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    assert client.post("/api/agent/tasks", json=dict(request, allow_form_input=True)).status_code == 422
    assert client.post("/api/agent/preview", json=dict(request, output_format="csv")).status_code == 422
    assert client.post("/api/agent/tasks", json=dict(request, adaptive="yes")).status_code == 422
    assert client.post("/api/agent/tasks", json=dict(request, prior_evaluation={})).status_code == 422


def test_revisions_are_linked_to_terminal_scoped_jobs(client, target, monkeypatch):
    from app.db import Job

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    request = dict(website_id=target["id"], objective="Find every exhibit with an audio guide.", adaptive=True)
    first = client.post("/api/agent/tasks", json=request).json()
    parent = first["planning"]["specification"]["evaluator"]
    updated = dict(request, revision_of=first["id"], objective="Find every exhibit without an audio guide.")
    assert client.post("/api/agent/tasks", json=updated).status_code == 409
    with transaction() as session:
        session.get(Job, first["id"]).status = "cancelled"
    edited = client.post("/api/agent/tasks", json=updated, headers={"Idempotency-Key": "new-revision"})
    assert edited.status_code == 201, edited.text
    second = edited.json()["planning"]["specification"]["evaluator"]
    assert second["parent"] == {"digest": parent["digest"], "job": first["id"], "revision": 1}
    assert second["revision"] == 2 and second["digest"] != parent["digest"]
    assert any(n["negative"] for n in second["nodes"])
    assert client.get("/api/agent/tasks/" + first["id"]).json()["planning"]["specification"]["evaluator"] == parent
    assert (
        client.post("/api/agent/tasks", json=updated, headers={"Idempotency-Key": "new-revision"}).json()["id"]
        == edited.json()["id"]
    )
    other = dict(updated, adaptive=False, revision_of=None)
    assert client.post("/api/agent/tasks", json=other, headers={"Idempotency-Key": "new-revision"}).status_code == 409


def test_logic_only_allows_bounded_sourced_dependencies():
    from app.agent.adaptive.logic import Evaluator, Status, resolve
    from app.agent.adaptive.requirements import check_proposal, compile_request

    request = "Find gear with (a spindle or a lever) and if outdoors, a seal. Prefer bronze. Give mass."
    spec = compile_request(request)
    assert not spec.clarification
    assert Evaluator.model_validate_json(spec.model_dump_json()) == spec
    assert all(spec.instruction[n.start : n.end] == n.text for n in spec.nodes)
    support = {i: Status.SUPPORTED for i in spec.atoms}
    assert resolve(spec, support) == Status.SUPPORTED
    alt = next(n for n in spec.nodes if n.op == "any")
    cond = next(n for n in spec.nodes if n.op == "if")
    support[alt.children[0]] = Status.CONFLICT
    assert resolve(spec, support) == Status.SUPPORTED
    support[alt.children[1]] = Status.CONTRADICTED
    assert resolve(spec, support) == Status.CONFLICT
    support[alt.children[0]] = Status.SUPPORTED
    support[cond.children[1]] = Status.CONTRADICTED
    assert resolve(spec, support) == Status.CONTRADICTED
    support[cond.children[0]] = Status.UNKNOWN
    assert resolve(spec, support) == Status.UNKNOWN
    support[cond.children[0]] = Status.CONTRADICTED
    assert resolve(spec, support) == Status.SUPPORTED
    with pytest.raises(ValueError):
        resolve(spec, {spec.root: Status.SUPPORTED})
    proposal = spec.serialize()
    assert not check_proposal(spec, proposal)
    proposal["roles"]["mandatory"].append("made locally")
    proposal["roles"]["fields"].clear()
    assert set(check_proposal(spec, proposal)) == {"unsupported_mandatory", "omitted_fields", "changed_evaluator"}
    for modify in (dict(children=(spec.root,)), dict(text="old task"), dict(op="atom")):
        draft = spec.model_dump()
        draft["nodes"][spec.root].update(modify)
        with pytest.raises(ValueError):
            Evaluator.model_validate(draft)


@pytest.mark.parametrize(
    "text",
    [
        "Find shells with spikes and no spikes.",
        "Find shells with mass above 3 kg and mass below 3000 g.",
        "Find shells with mass over 2 mm and mass under 8 kg.",
        "Find shells with a ridge or a pearl and spots.",
    ],
)
def test_contradiction_or_unresolved_scope_requires_clarification(client, target, monkeypatch, text):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    request = dict(website_id=target["id"], objective=text, adaptive=True)
    preview = client.post("/api/agent/preview", json=request)
    assert preview.status_code == 200
    assert preview.json()["specification"]["ambiguities"][0]["category"] == "clarify"
    assert client.post("/api/agent/tasks", json=request).status_code == 422


def test_numeric_logic_requires_dimension_and_correct_boundary():
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.quantities import bounds, compare

    expected = bounds("under 3 kg")[0]
    assert compare(expected, bounds("2999 g")[0]) == Status.SUPPORTED
    assert compare(expected, bounds("3000 g")[0]) == Status.CONTRADICTED
    assert compare(expected, bounds("at least 4 kg")[0]) == Status.CONTRADICTED
    assert compare(expected, bounds("under 5 kg")[0]) == Status.UNKNOWN
    assert compare(expected, bounds("2 km")[0]) == Status.UNKNOWN
    assert compare(bounds("at least 20 MW")[0], bounds("20000 kW")[0]) == Status.SUPPORTED
    # Milliwatts now have a verified SI scale. Micro- and picowatts
    # still require an explicit definition before comparing to watts.
    assert compare(bounds("at least 20 MW")[0], bounds("20 mW")[0]) == Status.CONTRADICTED
    assert compare(bounds("at least 20 MW")[0], bounds("20000000000 mW")[0]) == Status.SUPPORTED
    assert compare(bounds("at least 20 MW")[0], bounds("20 μW")[0]) == Status.UNKNOWN
    assert compare(bounds("at least 20 MW")[0], bounds("20 pW")[0]) == Status.UNKNOWN


@pytest.mark.browser
@pytest.mark.usefixtures("fixture_server")
async def test_worker_records_scope_on_failed_publication(client, target, monkeypatch):
    from app.agent import routing, directory
    from app.jobs import claim
    from app.worker import execute
    from app.db import Job

    def reject(*args, **kwargs):
        pytest.fail("legacy semantics used in the new route")

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    monkeypatch.setattr(routing, "directory_intent", reject)
    monkeypatch.setattr(directory, "_classify", reject)
    body = dict(
        website_id=target["id"],
        objective="Find all stabilizers with a magnetic latch. Show serial code.",
        max_steps=2,
        memory_enabled=False,
        adaptive=True,
    )
    response = client.post("/api/agent/tasks", json=body)
    assert response.status_code == 201, response.text
    before = response.json()
    await execute(*claim())
    after = client.get("/api/agent/tasks/" + before["id"]).json()
    definition = before["planning"]["specification"]["evaluator"]
    assert after["status"] == "failed" and after["model_calls"] == 0
    assert after["planning"]["specification"]["evaluator"] == definition
    assert after["execution"]["strategy"] == "adaptive"
    assert after["memory"]["visited_urls"]
    with transaction() as session:
        receipt = session.get(Job, before["id"]).execution_state["objective_outcome"]
        assert receipt["outcome"] == "insufficient_evidence" and receipt["evaluator_digest"] == definition["digest"]


def test_geography_dates_bounds_and_additional_success_criteria_are_scoped():
    from app.agent.adaptive.logic import Status
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.quantities import bounds, compare

    request = "Find three collections in Terra that began on or after 2020-02-29 and weigh under 2 kg."
    extra = "No substituted samples."
    spec = compile_request(request, [request, extra])
    assert spec.minimum == 3 and not spec.exhaustive
    assert any(n.source == 2 and n.text == extra[:-1] and n.negative for n in spec.nodes)
    assert [n.text for n in spec.nodes if n.kind == "location"] == ["in Terra"]
    assert not spec.clarification
    dates = [b for n in spec.nodes for b in n.bounds if b.unit == "calendar_day"]
    assert len(dates) == 1
    expected = dates[0]
    assert request[expected.start : expected.end] == "on or after 2020-02-29"
    assert compare(expected, bounds("February 29, 2020")[0]) == Status.SUPPORTED
    assert compare(expected, bounds("28 February 2020")[0]) == Status.CONTRADICTED
    assert compare(bounds("before 2021")[0], bounds("in 2020")[0]) == Status.SUPPORTED
    assert compare(bounds("after 2020")[0], bounds("in 2020")[0]) == Status.CONTRADICTED
    assert compare(bounds("by 2020")[0], bounds("2020-12-31")[0]) == Status.SUPPORTED
    assert (
        compare(bounds("above 999999999999999999999.99999999 g")[0], bounds("999999999999999999999.999999991 g")[0])
        == Status.SUPPORTED
    )
    with pytest.raises(ValueError):
        bounds("after 2021-02-29")


def test_polarity_without_silent_negation_or_blanket_exclusion():
    from app.agent.adaptive.logic import Status, resolve
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request("Find instruments without a battery or a cable.")
    assert spec.nodes[spec.nodes[spec.root].children[-1]].op == "not"
    result = {i: Status.CONTRADICTED for i in spec.atoms}
    result[spec.atoms[0]] = Status.SUPPORTED
    assert resolve(spec, result) == Status.SUPPORTED
    result[spec.atoms[-1]] = Status.UNKNOWN
    assert resolve(spec, result) == Status.UNKNOWN
    result[spec.atoms[-1]] = Status.SUPPORTED
    assert resolve(spec, result) == Status.CONTRADICTED
    spec = compile_request("Find instruments that do not operate without a battery.")
    assert not spec.nodes[spec.atoms[-1]].negative
    spec = compile_request("Find instruments with no more than 4 or fewer wires.")
    assert not spec.nodes[spec.atoms[-1]].negative


@pytest.mark.parametrize(
    "part", ["x and " * 34 + "y", "(" * 12 + "x" + ")" * 12, "[x)", "x or", "()", "x < " + ("9" * 50)]
)
def test_bounded_syntax_and_invalid_dependencies(part):
    from app.agent.adaptive.requirements import compile_request

    with pytest.raises(ValueError):
        compile_request("List artifacts with " + part)


def test_equivalent_renamings_and_preference_changes_never_grant_proof():
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.logic import Status, resolve

    for symbol in ("tessar", "penumbra", "Q7T Δ"):
        request = f"Find all particles with {symbol} and without luminescence."
        simple = compile_request(request)
        renamed = compile_request(request + " Prefer a large diameter. Show mass.")
        assert simple.identity != renamed.identity
        assert simple.roles()["mandatory"] == renamed.roles()["mandatory"]
        assert resolve(renamed, {}) == Status.UNKNOWN
        for i in renamed.atoms:
            facts = {j: Status.SUPPORTED for j in renamed.atoms if j != i}
            assert resolve(renamed, facts) == Status.UNKNOWN
            facts[i] = Status.CONTRADICTED
            assert resolve(renamed, facts) == Status.CONTRADICTED
            facts[i] = Status.CONFLICT
            assert resolve(renamed, facts) == Status.CONFLICT


@pytest.mark.parametrize(
    "text",
    [
        "Never visit this page. Just explain its title.",
        "Find all stones. Do not remember this.",
        "Find stones and don't leave this page.",
        "Please don't use the browser.",
        "Find stones. Save the result as CSV.",
        "Find stones as JSON.",
    ],
)
def test_prohibitions_and_unsupported_deliveries_block_before_a_job(client, target, monkeypatch, text):
    from app.db import Job

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    request = dict(website_id=target["id"], adaptive=True, objective=text)
    assert client.post("/api/agent/tasks", json=request).status_code == 422
    with transaction() as session:
        assert not session.query(Job).count()


def test_task_permissions_and_criteria(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    monkeypatch.setattr(settings(), "memory_enabled", True)
    assert client.get("/api/agent/config").json()["adaptive_intelligence"] is True
    request = dict(website_id=target["id"], adaptive=True, objective="Find all cells.", memory_enabled=True)
    assert (
        client.post("/api/agent/tasks", json=dict(request, success_criteria=["Never open a website."])).status_code
        == 422
    )
    for path in ("tasks", "preview"):
        assert client.post("/api/agent/" + path, json=dict(request, output_format="csv")).status_code == 422
    result = client.post("/api/agent/tasks", json=request).json()
    assert not any(
        result["options"][flag]
        for flag in (
            "memory_enabled",
            "session_persistence",
            "allow_downloads",
            "allow_search_input",
            "allow_form_input",
            "visual_reasoning",
        )
    )


def test_role_and_polarity_resist_scope_mutation():
    from app.agent.adaptive.requirements import compile_request

    assert compile_request("List all photographs of lions.").target == "photographs of lions"
    assert compile_request("Blue canisters without mercury.").target == "Blue canisters"
    spec = compile_request("List red or blue cells with guards.")
    assert spec.target == "red or blue cells" and (spec.clarification or len(spec.atoms) == 2)
    for request in ("A seal is required but a label is optional.", "Prefer a label but a seal is required."):
        ev = compile_request("List all cells. " + request)
        assert len(ev.roles()["mandatory"]) == 2 and "seal" in ev.roles()["mandatory"][-1]
        assert len(ev.roles()["optional"]) == 1 and "label" in ev.roles()["optional"][0]
    ev = compile_request("List all cells.", ["Prefer silver and brass.", "Show mass."])
    assert ev.roles()["mandatory"] == ["cells"] and ev.roles()["fields"] == ["mass"]
    assert "brass" in " ".join(ev.roles()["optional"])
    ev = compile_request("List all cells. Exclude damaged ones. Show size.")
    assert ev.roles()["fields"] == ["size"] and ev.nodes[ev.atoms[1]].negative
    ev = compile_request("List every wheel and show its width and grade.")
    assert ev.roles()["mandatory"] == ["wheel"] and ev.roles()["fields"] == ["width", "grade"]
    ev = compile_request("List every wheel. Return the field 'not calibrated'.")
    assert ev.roles()["fields"] and ev.roles()["mandatory"] == ["wheel"]


def test_explicit_scope_and_compound_logic():
    from app.agent.adaptive.logic import Status, resolve
    from app.agent.adaptive.requirements import compile_request

    s, c = Status.SUPPORTED, Status.CONTRADICTED
    ev = compile_request("Find all cells with positive signal only if sealed.")
    assert not ev.clarification
    assert [ev.nodes[i].text for i in ev.atoms] == ["cells", "positive signal", "sealed"]
    assert resolve(ev, dict(zip(ev.atoms, [s, s, c]))) == c
    assert resolve(ev, dict(zip(ev.atoms, [s, c, s]))) == s
    ev = compile_request("Find all bells without (cracks or chips) or with a valid repair certificate.")
    assert not ev.clarification
    assert resolve(ev, dict(zip(ev.atoms, [s, s, c, s]))) == s
    assert resolve(ev, dict(zip(ev.atoms, [s, s, c, c]))) == c
    ev = compile_request("List cells with no cracks or no chips.")
    assert not ev.clarification and ev.nodes[ev.atoms[-1]].negative
    assert resolve(ev, dict(zip(ev.atoms, [s, c, s]))) == s
    assert compile_request("List wheels with (cracks and no cracks).").clarification
    assert not compile_request("List wheels with ((cracks and no cracks) or spokes).").clarification
    ev = compile_request("List wheels with no fewer than 4 modes.")
    assert not ev.nodes[ev.atoms[-1]].negative


def test_ranges_dimensions_currency_counts_and_dates():
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.quantities import bounds

    ev = compile_request("List three to five red resonators.")
    assert (ev.minimum, ev.maximum, ev.target) == (3, 5, "red resonators")
    ev = compile_request("Find two or more names with valid signatures.")
    assert ev.minimum == 2 and ev.maximum is None and ev.target == "names"
    assert compile_request("List 2024 winners.").clarification
    for term in (
        "a diameter between 2 mm and 1 mm",
        "mass at least 20 g and below 2 g",
        "dated between 2024-02-15 and 2024-01-15",
    ):
        assert compile_request("Find all bells with " + term + ".").clarification
    for text, unit in (("price under $10", "$"), ("under 5kg", "kg")):
        (measure,) = bounds(text)
        assert measure.unit == unit and measure.comparison == "lt"
    assert compile_request("List samples with a price under $10.").clarification


@pytest.mark.parametrize("damage", ["permissions", "allowed_domains", "source_hash", "intent", "route", "memory"])
def test_corrupted_scope_cannot_reach_navigation(client, target, monkeypatch, damage):
    from app.agent.runner import AgentRunner
    from app.jobs import claim

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    request = dict(website_id=target["id"], objective="List all medallions. Prefer copper.", adaptive=True)
    identifier = client.post("/api/agent/tasks", json=request).json()["id"]
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        memory = deepcopy(task.memory)
        plan = memory["planning"]
        if damage == "intent":
            plan["plan"]["intent"]["optional_outcomes"] = ["A fabricated preference"]
        elif damage == "route":
            plan["route"] = "general"
        elif damage == "memory":
            task.options = {**task.options, "memory_enabled": True}
        else:
            plan["specification"][damage] = {
                "permissions": {"form_input": True},
                "allowed_domains": ["else.invalid"],
                "source_hash": "bad",
            }[damage]
        task.memory = memory
    with pytest.raises(ValueError):
        AgentRunner(*claim())


def test_damaged_receipt_cannot_project_verification(client, target, monkeypatch):
    from app.db import Job
    from app.agent.api import task_output
    from app.agent.report_views import job_summary

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    request = dict(website_id=target["id"], objective="List all medallions.", adaptive=True)
    identifier = client.post("/api/agent/tasks", json=request).json()["id"]
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        job = session.get(Job, identifier)
        session.expunge_all()
        job.status = "completed"
        task.result = {"verification": {"complete": True}, "partial": False, "evaluator_digest": "bad"}
        job.execution_state = {
            "objective_outcome": {
                "version": 1,
                "verified_count": 1,
                "required_count": 1,
                "unit": "records",
                "outcome": "verified_complete",
                "missing": [],
                "evaluator_digest": "bad",
            }
        }
        view = task_output(job, task)
        assert view["execution"]["assessment"]["outcome"] != "verified" and not view["result"]
        assert job_summary(job, task)["execution_state"]["objective_outcome"]["outcome"] == "unresolved"


@pytest.mark.parametrize(
    "text",
    [
        "No site visits. List medals.",
        "Only use the text I've supplied. Identify collections.",
        "List medals that include inscriptions and do not visit any website.",
        "List bronze medals without opening a new page.",
        "List green medals. You must not use other pages.",
    ],
)
def test_ambiguous_subject_of_a_prohibition_is_unresolved(text):
    from app.agent.adaptive.requirements import compile_request

    assert compile_request(text).clarification


def test_restrictive_relative_scope_and_possessive_are_not_directives():
    from app.agent.adaptive.requirements import compile_request

    ev = compile_request("Find medals that do not contain lead and have the athletes' names.")
    assert not ev.clarification
    assert [ev.nodes[i].negative for i in ev.atoms] == [False, True, False]
    ev = compile_request("In the supplied inventory, find all rings without chips.")
    assert ev.roles()["mandatory"] == ["In the supplied inventory", "rings", "without chips"]
    assert ev.target == "rings"
    ev = compile_request("List all trophies. Optional: satin lining.")
    assert ev.roles()["optional"] and not ev.clarification


def test_general_syntax_data_has_no_network_fallback(tmp_path, monkeypatch):
    from app.agent.adaptive import language

    language.grammar.cache_clear()
    try:
        location = tmp_path / "parts.json"
        location.write_text("{}")
        monkeypatch.setattr(language, "__file__", str(tmp_path / "language.py"))
        with pytest.raises(ValueError, match="syntax"):
            language.tags("the")
    finally:
        language.grammar.cache_clear()


def test_second_reading_can_locate_disputes_without_changing_the_contract(monkeypatch):
    from app.agent.adaptive import syntax
    from app.agent.adaptive.requirements import compile_request

    request = "List all orbs with a date. Include coat thickness. Prefer brown."
    spec = compile_request(request)
    roles = spec.roles()
    marker = "coat thickness"
    start = request.index(marker)
    monkeypatch.setattr(syntax, "spans", lambda text, model: [("R", start, start + len(marker))])
    reconsidered = compile_request(request)
    report = reconsidered.serialize()["reading"]
    assert report["status"] == "advisory"
    assert report["differences"] == [
        {"start": start, "end": start + len(marker), "role": "fields", "alternative": "mandatory"}
    ]
    assert reconsidered.roles() == roles and reconsidered.identity == spec.identity
    monkeypatch.setattr(syntax, "spans", lambda text, model: [("T", start, 9999)])
    assert compile_request(request).serialize()["reading"]["status"] == "invalid"


def test_generalization_resource_never_grants_or_discloses_data(monkeypatch):
    from app.agent.adaptive import syntax
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.language import tokenize

    marker = "XaTaLaN"
    request = f"List all {marker} with flanges. Show width."
    assert not any(marker.casefold() in k.lower() for r in syntax.features(tokenize(request)) for k in r)
    assert compile_request(request).serialize()["reading"]["status"] == "advisory"

    def missing():
        raise FileNotFoundError

    monkeypatch.setattr(syntax, "parameters", missing)
    spec = compile_request(request).serialize()
    assert spec["reading"]["status"] == "unavailable"
    assert spec["roles"]["mandatory"] == [marker, "flanges"]


@pytest.mark.parametrize(
    ("objective", "extra"),
    [
        ("List all red tags (do not open the site).", []),
        ("List all red tags. No site visits.", []),
        ("List all red tags.", ["No site visits."]),
        ("List all red tags. The website must not be visited.", []),
        ("List all red tags. I do not authorize any browsing.", []),
        ("List all red tags without any browsing.", []),
        ("List all red tags. Only use my notes.", []),
        ("List all red tags. Avoid visiting the website.", []),
        ("List all relays that transmit pulses. Stay on this page.", []),
        ("List all relays that transmit pulses. Use the current page alone.", []),
        ("List all relays that transmit pulses. Avoid other pages.", []),
        ("List all relays on this page.", []),
        ("List all relays.", ["Restrict yourself to the first document."]),
        ("List all relays, just from here.", []),
        ("List all relays. Rely solely on this text.", []),
        ("List all relays. Stay within the current source.", []),
        ("List all red tags [you mustn't look outside this text].", []),
    ],
)
def test_read_control_is_separate_from_interpretation(client, target, monkeypatch, objective, extra):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    req = dict(website_id=target["id"], objective=objective, success_criteria=extra, adaptive=True)
    assert client.post("/api/agent/tasks", json=req).status_code == 422


@pytest.mark.parametrize(
    "q",
    [
        "List all red tags that do not contain mercury.",
        'List photos with the label "do not visit".',
        "I want jars that do not contain water.",
    ],
)
def test_scoped_negatives(client, target, monkeypatch, q):
    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    req = dict(website_id=target["id"], objective=q, adaptive=True)
    assert client.post("/api/agent/tasks", json=req).status_code == 201


def test_damaged_markers_cannot_fall_through(client, target, monkeypatch):
    from app.db import Job
    from app.agent.runner import AgentRunner
    from app.agent.api import task_output
    from app.agent.report_views import job_summary, jobs_with_reports
    from app.jobs import claim
    from sqlalchemy import select

    monkeypatch.setattr(settings(), "adaptive_intelligence", True)
    body = dict(website_id=target["id"], objective="List all medallions. Prefer copper.", adaptive=True)
    identifier = client.post("/api/agent/tasks", json=body).json()["id"]
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        task.options = {k: v for k, v in task.options.items() if k != "adaptive"}
        memory = deepcopy(task.memory)
        memory["planning"].pop("route")
        task.memory = memory
    monkeypatch.setattr(settings(), "adaptive_intelligence", False)
    with pytest.raises((ValueError, PermissionError)):
        AgentRunner(*claim())
    with transaction() as session:
        job, task = session.execute(jobs_with_reports(select(Job).where(Job.id == identifier))).one()
        assert task is not None
        # The summary projection deliberately omits counters needed by the
        # independent detail view. Load the detail row before detaching it.
        session.refresh(
            task, ["pending_step_id", "prompt_tokens", "completion_tokens", "model_calls", "model_latency_ms"]
        )
        session.expunge_all()
        job.status = "completed"
        task.result = dict(verification={"complete": True}, partial=False, evaluator_digest="bad")
        job.execution_state = {
            "objective_outcome": dict(
                version=1,
                verified_count=1,
                required_count=1,
                unit="records",
                outcome="verified_complete",
                missing=[],
                evaluator_digest="bad",
            )
        }
        assert job_summary(job, task)["execution_state"]["objective_outcome"]["outcome"] == "unresolved"
        assert not task_output(job, task)["result"]
        assert job_summary(job, None)["execution_state"]["objective_outcome"]["outcome"] == "unresolved"
