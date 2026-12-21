"""An observed field projection can be the answer to a named column request."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent.claim_review import completion_digest, publishable
from app.agent.contracts import Decision, Verification
from app.agent.runner import AgentRunner
from app.jobs import claim
from test_agent import agent_config, new_task  # noqa: F401

TITLE = "Depot transfers"
GOAL = f"Report Code and Region for {TITLE}"


async def observe(client, target, *, heading=TITLE, labels=("Code", "Region"), goal=GOAL,
                  included=True, rules=(), linked=True, missing=False, region="Inland"):
    new_task(client, target, objective=goal, memory_enabled=False, success_criteria=list(rules) or [goal])
    worker = AgentRunner(*claim())
    group = {
        "id": 1, "kind": "list", "label": heading, "context": [], "observed_count": 2, "truncated": False,
        "records": [
            {"segments": [{"label": k, "value": v} for k, v in zip(labels, item, strict=True)]}
            for item in (("RC3", "Coastal"), ("GY2", "N/A" if missing else region))
        ],
    }
    url = target["base_url"]
    worker.controller = SimpleNamespace(page=SimpleNamespace(url=url), observer=SimpleNamespace(structural_groups={1: group}))
    page = {"url": url, "title": "Annual review", "record_groups": [{"id": 1}], "http_status": 200}
    worker.memory["execution_route"] = {"name": "general"}
    worker.research_mode = False
    worker.checkpoint = AsyncMock()
    await worker.prepare_plan(page, deterministic=True)
    proposal = dict(observation="One collection visible", reason="Capture the visible columns",
                    expected_result="A sourced list", confidence=1)
    mapping = [{"name": "Code", "position": 1}, {"name": "Region", "position": 2}]
    worker.capture_records(Decision(decision="CAPTURE_RECORDS", **proposal, capture={
        "identity": 1, "group": 1, "fields": mapping if included else mapping[:1],
    }), page, worker.controller, 9)
    if not linked:
        worker.memory["evidence"].append(dict(id="elsewhere", url=url, step_id=10, quote="An unrelated summary."))
    await worker.prepare_plan(page, deterministic=True)

    async def optimistic(kind, payload, schema):
        assert kind == "verify"
        return Verification(complete=True, explanation="I read the list.", checks=[
            dict(criterion=c, met=True, evidence_ids=["capture-9"] if linked or c != goal else ["elsewhere"])
            for c in payload["success_criteria"]
        ])

    worker.ask_model = optimistic
    completion = Decision(decision="COMPLETE", **proposal,
                          claims=[dict(text="Entries observed for " + heading, evidence_ids=["capture-9"])])
    return worker, completion


@pytest.mark.parametrize("change", ["none", "drop", "header", "value", "scope", "receipt", "evidence", "duplicate"])
async def test_projection_is_independently_checked_on_restore(client, target, agent_config, change):  # noqa: F811
    agent, decision = await observe(client, target)
    original = await agent.complete(decision)
    assert original["verification"]["complete"] and publishable(original, agent.memory)
    assert len(original["structured_records"]) == 2
    result = deepcopy(original)
    first = result["structured_records"][0]
    if change == "drop":
        result["structured_records"].pop()
    elif change == "header":
        first["observed_labels"] = ["Code"]
    elif change == "value":
        first["fields"]["Region"] = "Changed"
    elif change == "scope":
        agent.memory["structured_capture"]["scope"][2] = "Unrelated"
    elif change == "receipt":
        agent.memory["capture_receipts"].clear()
    elif change == "evidence":
        agent.memory["evidence"][0]["quote"] = result["evidence"][0]["quote"] = "New title"
    elif change == "duplicate":
        result["structured_records"][1] = first
    agent.memory["completion_digest"] = completion_digest(result)
    assert publishable(result, agent.memory, require_receipt=True) == (change == "none")


@pytest.mark.parametrize("kwargs", [
    dict(heading="Depot transfers forecast"), dict(labels=("Code", "Manager")),
    dict(labels=("Code", "")), dict(missing=True), dict(included=False),
    dict(goal=GOAL + " for overseas projects"), dict(goal=GOAL + " in 2020"),
    dict(goal=GOAL + ". What is the maximum weight?"),
    dict(goal="Report Code and Region and Zone for " + TITLE),
    dict(rules=[GOAL, "What is the maximum weight?"]), dict(linked=False),
])
async def test_projection_cannot_replace_unbound_requests(client, target, agent_config, kwargs):  # noqa: F811
    agent, decision = await observe(client, target, **kwargs)
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await agent.complete(decision)


@pytest.mark.parametrize("verb", ["Report", "return", "show", "give", "provide", "output", "Please show", "Give me"])
async def test_equivalent_field_clauses_share_a_projection(client, target, agent_config, verb):  # noqa: F811
    from app.agent.deliverables import requested_outputs

    goal = f"{verb} Code and Region for {TITLE}."
    assert requested_outputs(goal).fields == {"code", "region"}
    agent, decision = await observe(client, target, goal=goal)
    result = await agent.complete(decision)
    assert result["verification"]["complete"] and publishable(result, agent.memory)


@pytest.mark.parametrize("value", [
    "no data", "Unreported", "TBC", "tba", "No information", "n/a", "not provided", "NOT RECORDED",
    "Not disclosed", "not reported", "undisclosed", "nil", "UndefIned", "T.B.D.", "—", "unreported.",
])
async def test_a_placeholder_in_one_returned_row_is_a_gap(client, target, agent_config, value):  # noqa: F811
    agent, decision = await observe(client, target, region=value)
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await agent.complete(decision)


@pytest.mark.parametrize("value", ["No Information Road", "Nothing Hill", "Nile", "TBC Park", "Nottingham"])
async def test_a_legitimate_longer_value_remains_evidence(client, target, agent_config, value):  # noqa: F811
    agent, decision = await observe(client, target, region=value)
    result = await agent.complete(decision)
    assert result["verification"]["complete"] and publishable(result, agent.memory)


@pytest.mark.parametrize("verb", ["Report", "Return", "Show", "Give me", "Please provide", "Output"])
async def test_valid_columns_do_not_answer_a_different_collection(client, target, agent_config, verb):  # noqa: F811
    goal = f"{verb} Code and Region for {TITLE}."
    agent, decision = await observe(client, target, goal=goal, heading="Overseas terminals")
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await agent.complete(decision)


@pytest.mark.parametrize("verb", ["Output", "Report", "Provide", "Please show"])
@pytest.mark.parametrize("tail", [
    ". Do not send messages.", "; never submit forms.", "\nNever use site search.", "!", "? Do not send messages.",
])
@pytest.mark.parametrize("valid_heading", [False, True])
async def test_compound_projection_keeps_scope(client, target, agent_config, verb, tail, valid_heading):  # noqa: F811
    goal = f"{verb} Code and Region for {TITLE}{tail}"
    heading = TITLE if valid_heading else "Unrelated warehouse"
    agent, decision = await observe(client, target, goal=goal, heading=heading)
    if valid_heading:
        result = await agent.complete(decision)
        assert result["verification"]["complete"] and publishable(result, agent.memory)
    else:
        with pytest.raises(ValueError, match="Goal verification incomplete"):
            await agent.complete(decision)


@pytest.mark.parametrize("tail", [
    ". Where were the goods purchased?", "; identify the carrier.",
    ". When did the terminal open?", ". Output Clerk and Code for the second warehouse.",
])
async def test_unproven_obligation_survives_verified_columns(client, target, agent_config, tail):  # noqa: F811
    agent, decision = await observe(client, target, goal="Output Code and Region for " + TITLE + tail)
    with pytest.raises(ValueError, match="Goal verification incomplete"):
        await agent.complete(decision)
