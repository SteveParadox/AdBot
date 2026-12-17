"""Exercise short read-only questions without depending on a public site or provider."""
import pytest
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.agent.contracts import ExcerptSelection, Verification
from app.agent.discovery import requested_link, update_frontier
from app.agent.research import capture_evidence, lookup_excerpts, matching_fields, ranked_chunks
from app.agent.routing import factual_question, select_route
from app.agent.runner import AgentRunner
from app.fixture import app as fixture_app
from app.jobs import claim
from app.security import Policy
from app.worker import execute
from test_agent import agent_config, agent_servers, new_task, set_url  # noqa: F401


@pytest.mark.parametrize("objective", [
    "When did the museum reopen?",
    "Where and when was the instrument assembled?",
    "Which route serves the harbor?",
    "From the reference chart, which adapter carries the fastest signal?",
    "Visit the north depot. Who manages the inventory?",
])
def test_question_routes_keep_the_literal_task(objective):
    assert select_route(objective, {}).name == "informational"
    assert select_route(objective, {"output_format": "json"}).name == "configured_extraction"


@pytest.mark.parametrize("objective", [
    "Visit the depot and submit a purchase. When will it ship?",
    "Open the settings. Which editor should I choose?",
    "Where and when can I register?",
    "Which tool is best for the job?",
    "Where was it made? Then send a message.",
    "Open the monthly report.",
])
def test_no_factual_shortcut_for_other_operations(objective):
    assert not factual_question(objective)
    assert select_route(objective, {}).name != "informational"


def test_short_rows_need_both_the_right_context_and_a_matching_field():
    objective = "What is the tag of the Beacon Array?"
    chunks = ranked_chunks(
        [{"row": True, "heading": "", "quote": text} for text in ["Tag R7", "Serial R8", "Tag"]],
        objective, "Beacon Array",
    )
    store = []
    page = {"url": "https://equipment.test/detail", "research_chunks": chunks, "title": "Beacon Array"}
    assert not capture_evidence({**page, "title": "Other"}, store, 1, [], [objective])
    assert not capture_evidence({**page, "http_status": 404}, store, 1, [], [objective])
    assert capture_evidence(page, store, 2, [], [objective]) == 1
    assert store[0]["quote"] == "Tag R7"
    assert store[0]["step_id"] == 2


def test_short_field_survives_a_full_capture_window_without_promoting_metadata():
    objective = "What is the tag of the Beacon Array?"
    chunks = [{"heading": "", "quote": f"The Beacon Array observation log for interval {i}."} for i in range(12)]
    chunks += [{"heading": "", "quote": "Tag: hidden metadata for the Beacon Array", "method": "json_ld"},
               {"heading": "", "quote": "Tag: R7"}]
    ranked = ranked_chunks(chunks, objective, "Beacon Array", prefer_fields=True)
    page = {"url": "https://equipment.test/detail", "title": "Beacon Array", "research_chunks": ranked}
    store = []
    assert capture_evidence(page, store, 3, [], [objective]) == 8
    assert any(row["extraction_method"] == "json_ld" for row in store)
    assert [row["quote"] for row in matching_fields(store, objective)] == ["Tag: R7"]
    excerpts = lookup_excerpts(store, objective)
    assert excerpts[0]["quote"] == "Tag: R7" and len(excerpts) <= 4
    assert all(row["extraction_method"] == "rendered_dom" for row in excerpts)


async def test_matching_label_cannot_hide_rendered_answers_or_conflicts():
    runner = AgentRunner.__new__(AgentRunner)
    runner.objective = "Where and when was the Beacon Array assembled?"
    runner.factual_lookup = True
    runner.verification_criteria = lambda: [runner.objective]
    label = "Beacon Array: Maintenance and cleaning instructions."
    answer = "The Beacon Array was assembled in Stockholm on 14 January 1980."
    conflict = "The Beacon Array was assembled in Oslo on 21 August 1982."
    hidden = "The Beacon Array was assembled in Tokyo on 8 April 1981."
    chunks = [{"heading": "Beacon Array", "quote": quote} for quote in [label, answer, conflict]]
    chunks.append({"heading": "", "quote": hidden, "method": "json_ld"})
    page = {"url": "https://equipment.test/detail", "title": "Beacon Array", "elements": [],
            "research_chunks": ranked_chunks(chunks, runner.objective, "Beacon Array", prefer_fields=True)}
    runner.memory = {"planning": {}, "evidence": []}
    runner.policy = Policy(["equipment.test"])
    assert capture_evidence(page, runner.memory["evidence"], 3, [], [runner.objective]) == 4
    offered = []

    async def select(purpose, payload, schema):
        assert purpose == "synthesize" and schema is ExcerptSelection
        offered.extend(item["quote"] for item in payload["excerpts"])
        return schema(numbers=[])

    runner.ask_model = select
    assert await runner.informational_decision(page) is None
    assert set(offered) == {label, answer, conflict}


def test_selection_is_literal_and_cannot_forge_an_index_or_claim():
    evidence = [{"id": "stored-id", "quote": "Rate 7.50 EUR"}]
    assert ExcerptSelection(numbers=[]).draft(evidence).claims == []
    assert ExcerptSelection(numbers=[1, 1]).draft(evidence).model_dump() == {
        "claims": [{"text": "Rate 7.50 EUR", "evidence_ids": ["stored-id"]}]
    }
    for numbers in [[0], [-1], [1, 2]]:
        with pytest.raises(ValueError, match="unoffered"):
            ExcerptSelection(numbers=numbers).draft(evidence)
    for value in [[True], ["1"], [1.0], [1] * 7]:
        with pytest.raises(ValidationError):
            ExcerptSelection(numbers=value)
    with pytest.raises(ValidationError):
        ExcerptSelection(numbers=[1], text="Forged answer")


def test_navigation_requires_a_single_authorized_ordinary_destination():
    policy = Policy(["equipment.test"])
    target = "https://equipment.test/docs/lunar-array"
    entry = dict(ordinary_link=True, role="link", name="Details", href=target, visible=True,
                 actionable=False, ambiguous=True)
    page = {"url": "https://equipment.test/", "elements": [entry, entry]}
    def match(parsed, excluded=()):
        return requested_link(parsed, "Lunar Array specifications", policy, excluded)

    assert match(page).url == target
    assert match(page, [target]) is None
    assert match({**page, "dialogs": [{"visible": True}]}) is None
    assert match({**page, "elements": [entry, dict(entry, href=target + "-v2")]}) is None
    for change in [dict(ordinary_link=False), dict(visible=False), dict(disabled=True), dict(frame={"id": 1}),
                   dict(href="https://outside.test/lunar-array"), dict(href=target + "#header"),
                   dict(form={"method": "get"}), dict(blocked_by_modal=True), dict(sensitive=True),
                   dict(href="javascript:void(0)"), dict(href="https://equipment.test:8012/lunar-array")]:
        assert match({**page, "elements": [{**entry, **change}]}) is None
    restricted = Policy(["equipment.test"], {"excluded_patterns": ["*/docs/*"]})
    assert requested_link(page, "Lunar Array specifications", restricted, []) is None


@pytest.mark.parametrize("ordinary", [True, False], ids=["tied", "nonordinary"])
@pytest.mark.parametrize("recovery", [False, True], ids=["initial", "recovery"])
async def test_rejected_source_is_not_replaced_by_generic_navigation(ordinary, recovery):
    runner = AgentRunner.__new__(AgentRunner)
    runner.objective = "Visit the Red Ridge station. When was Red Ridge opened?"
    runner.factual_lookup = True
    runner.factual_destination = factual_question(runner.objective)["destination"]
    runner.policy = Policy(["equipment.test"])
    elements = [dict(role="link", ordinary_link=ordinary, visible=True, actionable=True,
                     name="Red Ridge station " + name, href="https://equipment.test/" + name)
                for name in (["north", "south"] if ordinary else ["download"])]
    page = {"url": "https://equipment.test/", "elements": elements}
    assert requested_link(page, runner.factual_destination, runner.policy, []) is None
    # A recovered task may still have high-ranking candidates from generic discovery.
    frontier = update_frontier({}, page, runner.objective, runner.policy, [])
    assert frontier
    runner.memory = {"planning": {}, "evidence": [], "discovery_frontier": frontier}
    if recovery:
        assert runner.discovery_alternative(page) is None
    else:
        assert await runner.informational_decision(page) is None


@fixture_app.get("/signals", response_class=HTMLResponse)
def signals():
    return """<main><a href="/signals/red-ridge">View</a>
    <a href="/signals/blue-hill">View</a><a href="/signals/red-ridge">View</a>
    <a href="/signals/red-ridge/alt" onclick="return false">View</a></main>"""


@fixture_app.get("/signals/red-ridge", response_class=HTMLResponse)
def station():
    return """<main><h1>Red Ridge</h1><p>Opened: 1981</p>
    <p>The Red Ridge station was built in the western foothills.</p>
    <table><tr><th>Tag</th><td>Z3</td></tr><tr><th>Channels</th><td>12</td></tr>
    <tr><th>Manager</th><td>Ravi</td></tr></table></main>"""


@fixture_app.get("/signals/choice", response_class=HTMLResponse)
def station_choice():
    return """<main><a href="/signals/north">Red Ridge station north</a>
    <a href="/signals/south">Red Ridge station south</a>
    <a href="/signals/search">Search</a></main>"""


@pytest.mark.browser
async def test_worker_reassesses_an_unresolved_source_without_visiting_a_guess(
    client, target, agent_config, agent_servers, monkeypatch,  # noqa: F811
):
    async def blocked(self, purpose, payload, schema, *args, **kwargs):
        assert purpose == "decide"
        return schema(decision="FAIL", observation="Two matching stations", reason="Ambiguous source",
                      confidence=1, expected_result="Clarify the source", text="Which station?")

    monkeypatch.setattr(AgentRunner, "ask_model", blocked)
    set_url(client, target, "/signals/choice")
    task = new_task(client, target, objective="Visit the Red Ridge station. When was Red Ridge opened?",
                    mode="autonomous", allow_form_input=False, allow_search_input=True, max_steps=2)
    await execute(*claim())
    root = "/api/agent/tasks/" + task["id"]
    assert client.get(root).json()["status"] == "failed"
    steps = sorted(client.get(root + "/steps").json()["items"], key=lambda s: s["number"])
    assert [step["decision"]["decision"] for step in steps] == ["OBSERVE", "FAIL"]
    assert all(step["observation"]["url"].endswith("/signals/choice") for step in steps)


@pytest.mark.browser
@pytest.mark.parametrize("start,question,facts", [
    ("/signals", "Visit the Red Ridge station. When was Red Ridge opened?", ["Opened: 1981"]),
    ("/signals/red-ridge", "What is the tag of Red Ridge and how many channels are there?",
     ["Tag Z3", "Channels 12"]),
    ("/signals/red-ridge", "When was Red Ridge opened and where was it built?",
     ["Opened: 1981", "The Red Ridge station was built in the western foothills."]),
])
async def test_question_to_verified_source(client, target, agent_config, agent_servers, monkeypatch,  # noqa: F811
                                           start, question, facts):
    calls = []

    async def respond(self, purpose, payload, schema, *args, **kwargs):
        calls.append(purpose)
        assert payload["objective"] == question
        if purpose == "synthesize":
            assert schema is ExcerptSelection
            return schema(numbers=[e["number"] for e in payload["excerpts"] if e["quote"] in facts])
        assert purpose == "verify" and schema is Verification
        claims = payload["claims"]
        assert {c["text"] for c in claims} == set(facts)
        ids = [c["evidence_ids"][0] for c in claims]
        assert len(payload["success_criteria"]) == 1 + len(facts)
        return schema(complete=True, explanation="All facts are present.", checks=[
            dict(criterion=c, met=True, evidence_ids=ids if i == 0 else [ids[i - 1]])
            for i, c in enumerate(payload["success_criteria"])
        ])

    monkeypatch.setattr(AgentRunner, "ask_model", respond)
    set_url(client, target, start)
    task = new_task(client, target, objective=question, mode="autonomous", allow_form_input=False,
                    allow_search_input=False, allow_downloads=False, max_steps=3)
    await execute(*claim())
    root = "/api/agent/tasks/" + task["id"]
    saved = client.get(root).json()
    assert saved["status"] == "completed", saved.get("error_message")
    assert saved["result"]["verification"]["complete"]
    assert calls == ["synthesize", "verify"]
    steps = sorted(client.get(root + "/steps").json()["items"], key=lambda s: s["number"])
    if start == "/signals":
        assert steps[0]["decision"]["decision"] == "NAVIGATE"
        assert steps[0]["decision"]["url"].endswith("/red-ridge")
        assert all(not e["actionable"] for e in steps[0]["observation"]["elements"] if e["name"] == "View")
    for c in saved["result"]["claims"]:
        record = next(e for e in saved["result"]["evidence"] if e["id"] == c["evidence_ids"][0])
        assert record["step_id"] == steps[0]["id"]
        assert record["quote"] == c["text"] and record["verification_status"] == "verified"
        assert record["url"].endswith("/red-ridge")


@pytest.mark.browser
async def test_one_supported_excerpt_cannot_override_incomplete_objective(
    client, target, agent_config, agent_servers, monkeypatch,  # noqa: F811
):
    question = "What is the tag of Red Ridge and how many channels are there?"
    calls = []

    async def respond(self, purpose, payload, schema, *args, **kwargs):
        calls.append(purpose)
        if purpose == "synthesize":
            tag = next(e for e in payload["excerpts"] if e["quote"] == "Tag Z3")
            return schema(numbers=[tag["number"]])
        assert purpose == "verify" and schema is Verification
        objective, claim = payload["success_criteria"]
        assert payload["claims"][0]["text"] == "Tag Z3"
        assert any(e["quote"] == "Channels 12" for e in payload["evidence"])
        return schema(complete=False, explanation="The answer omits the channel count.", checks=[
            dict(criterion=objective, met=False, evidence_ids=[]),
            dict(criterion=claim, met=True, evidence_ids=payload["claims"][0]["evidence_ids"]),
        ])

    monkeypatch.setattr(AgentRunner, "ask_model", respond)
    set_url(client, target, "/signals/red-ridge")
    task = new_task(client, target, objective=question, mode="autonomous", allow_form_input=False,
                    allow_search_input=False, allow_downloads=False, max_steps=1)
    await execute(*claim())
    saved = client.get("/api/agent/tasks/" + task["id"]).json()
    assert calls == ["synthesize", "verify"]
    assert saved["status"] == "failed"
    assert saved["result"]["partial"] and not saved["result"]["verification"]["complete"]


@pytest.mark.parametrize("source,label,slug", [
    ("the north river depot", "South River Depot", "south-river-depot"),
    ("the Beacon Array 2026", "Beacon Array 2025", "beacon-array-2025"),
    ("the north river depot", "North River Depot", "south-river-depot"),
    ("the north river depot", "South River Depot", "north-river-depot"),
    ("the Beacon Array 2026", "Beacon Array 2026", "beacon-array-2025"),
    ("the Beacon Array 2026", "Beacon Array", "beacon-array"),
    ("the Beacon Array north", "Beacon Array south", "beacon-array-south"),
    ("the Beacon Array report", "Details", "beacon-array-v2"),
])
def test_shared_words_cannot_override_a_distinct_source(source, label, slug):
    entry = dict(ordinary_link=True, role="link", name=label, href="https://equipment.test/" + slug,
                 visible=True, actionable=True)
    page = {"url": "https://equipment.test/", "elements": [entry]}
    assert requested_link(page, source, Policy(["equipment.test"]), []) is None


def test_short_field_matches_subject_and_property_across_title_and_row():
    objective = "What is the tag of Beacon?"
    chunks = ranked_chunks([{"row": True, "heading": "", "quote": text}
                            for text in ("Tag R7", "Voltage 8")], objective, "Beacon")
    page = {"url": "https://equipment.test/detail", "title": "Beacon", "research_chunks": chunks}
    store = []
    assert capture_evidence({**page, "title": "Other"}, store, 1, [], [objective]) == 0
    assert capture_evidence(page, store, 2, [], [objective]) == 1
    assert [entry["quote"] for entry in store] == ["Tag R7"]


@pytest.mark.parametrize("destination,label,path", [
    ("the north river depot", "North River Depot", "north-river-depot"),
    ("the Beacon Array 2026", "Details", "beacon-array-2026"),
    ("the Eva Harper author profile", "View", "author/Eva-Harper"),
])
def test_distinct_source_name_can_use_visible_label_or_path(destination, label, path):
    url = "https://equipment.test/" + path
    entry = dict(ordinary_link=True, role="link", name=label, href=url, visible=True, actionable=True)
    page = {"url": "https://equipment.test/", "elements": [entry]}
    assert requested_link(page, destination, Policy(["equipment.test"]), []).url == url
