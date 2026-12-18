"""An earlier listing is provisional in light of later contrary observations."""

import json
from copy import deepcopy
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent import planning
from app.agent.claim_review import completion_digest, publishable
from app.agent.contracts import Decision
from app.agent.outcomes import receipt_for
from app.agent.qualification import consistent
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.agent.structure import RecordCapture, map_group, rejected_group, summarize_structure
from app.config import settings
from app.security import Policy


GOAL = "List 2 distinct accredited tutors."
CURRENT = "The tutor holds a current teaching accreditation."
LAPSED = "The tutor's accreditation has lapsed."
PENDING = "The tutor is waiting for an accreditation decision."
BASE = "https://example.test/tutors"
FIRST, SECOND, THIRD = ("Linden", CURRENT), ("Rowan", CURRENT), ("Hazel", CURRENT)


@pytest.fixture(autouse=True)
def local_state(monkeypatch):
    # These runners checkpoint through JSON. No SQL job or worker lease exists.
    async def run(function, *args):
        if function.__name__ != "persist":
            return function(*args)

    monkeypatch.setattr("app.agent.runner.database_call", run)


def decision(action, **kwargs):
    return Decision(decision=action, reason="Check each listing", observation="Observed tutor register",
                    expected_result="Verified tutors", confidence=1, **kwargs)


def runner(saved=None):
    agent = AgentRunner.__new__(AgentRunner)
    agent.options = {"success_criteria": [GOAL], "allow_form_input": False, "allow_downloads": False, "max_steps": 25}
    route = select_route(GOAL, agent.options)
    assert route.name == "enumeration"
    agent.objective, agent.enumeration_mode, agent.research_mode = GOAL, True, False
    agent.memory = saved or {"evidence": [], "visited_urls": [], "execution_route": asdict(route)}
    agent.model = SimpleNamespace(models_used=set())
    agent.snapshot = {"allowed_domains": ["example.test"]}
    agent.policy = Policy(agent.snapshot["allowed_domains"])
    agent.controller = SimpleNamespace()
    agent.checkpoint = AsyncMock()
    agent.artifact_verification_context = lambda: None

    async def optimistic(kind, payload, schema, **kwargs):
        if kind == "classify":
            assessments = []
            for row in payload["records"]:
                evidence = row["excerpts"]
                label = "excluded" if LAPSED in evidence else "unknown" if PENDING in evidence else "match"
                assessments.append({"id": row["id"], "classification": label, "evidence": 0 if label == "unknown" else 1})
            return schema(records=assessments)
        assert kind == "verify"
        # The independent count and source checks must survive a verifier
        # granting every criterion, including on an insufficient first page.
        return schema(complete=True, explanation="All criteria granted", checks=[
            {"criterion": criterion, "met": True, "evidence_ids": [e["id"] for e in payload["evidence"]]}
            for criterion in payload["success_criteria"]
        ])

    agent.ask_model = optimistic
    return agent


def group(rows):
    return {"id": 1, "kind": "row", "label": "Tutor register", "context": [], "observed_count": len(rows),
            "truncated": False, "static_table": True, "records": [
                {"segments": [{"label": "Name", "value": name}, {"label": "Description", "value": facts}]}
                for name, facts in rows
            ]}


async def observe(agent, rows, step, url=BASE):
    agent.controller.observer = SimpleNamespace(structural_groups={1: group(rows)})
    agent.controller.page = SimpleNamespace(url=url)
    page = {"url": url, "record_groups": [{"id": 1}], "http_status": 200}
    await agent.prepare_plan(page, deterministic=True)
    # Omit descriptive facts from the projected columns deliberately.
    capture = decision("CAPTURE_RECORDS", capture={"group": 1, "identity": 1,
                                                   "fields": [{"name": "Name", "position": 1}]})
    planning.guard(agent.memory["planning"], capture, page)
    agent.capture_records(capture, page, agent.controller, step)
    await agent.prepare_plan(page, deterministic=True)


async def finish(agent, step):
    done = decision("COMPLETE", claims=[{"text": "Accredited tutors", "evidence_ids": [f"capture-{step}"]}])
    planning.guard(agent.memory["planning"], done, {"url": agent.controller.page.url})
    return await agent.complete(done)


def restore(agent):
    return runner(json.loads(json.dumps(agent.memory)))


def retained(agent):
    return [row["identity"] for row in agent.memory.get("research_partial", {}).get("structured_records", ())]


def outcome(agent, result, valid=True):
    return receipt_for(agent, SimpleNamespace(execution_state={}, snapshot={}), result, publishable=valid)


async def first_page():
    agent = runner()
    await observe(agent, [FIRST], 1)
    with pytest.raises(ValueError, match="distinct qualifying"):
        await finish(agent, 1)
    assert retained(agent) == ["Linden"]
    return agent


@pytest.mark.parametrize("same_source", [True, False])
@pytest.mark.parametrize("resume", [True, False])
@pytest.mark.parametrize("facts", [LAPSED, PENDING])
async def test_changed_eligibility_is_withheld_before_and_after_classification(same_source, resume, facts):
    agent = await first_page()
    if resume:
        agent = restore(agent)
    await observe(agent, [("ＬＩＮＤＥＮ", facts), SECOND], 2, BASE if same_source else BASE + "/other")
    assert retained(agent) == []
    assert "linden" in agent.memory["enumeration_review"]["withheld"]
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 2)
    assert retained(agent) == ["Rowan"]
    assert outcome(agent, agent.memory["research_partial"], valid=False)["verified_count"] == 1


@pytest.mark.parametrize("same_source", [True, False])
async def test_standalone_withdrawal_survives_source_release_and_a_stale_positive_copy(same_source):
    agent = await first_page()
    await observe(agent, [("Linden", LAPSED)], 2, BASE if same_source else BASE + "/withdrawn")
    assert agent.memory["quantity_review"]["verified_count"] == 0
    assert agent.memory["quantity_review"]["outcome"] == "insufficient_evidence"
    with pytest.raises(ValueError, match="no qualifying"):
        await finish(agent, 2)
    assert "research_partial" not in agent.memory and "structured_capture" not in agent.memory
    agent = restore(agent)
    notice = agent.memory["enumeration_review"]["withheld"]["linden"]
    assert any(LAPSED in entry["excerpt"] and entry["step_id"] == 2 for entry in notice["observations"])
    await observe(agent, [FIRST, SECOND], 3, BASE + "/archive")
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 3)
    assert retained(agent) == ["Rowan"]
    agent = restore(agent)
    await observe(agent, [THIRD], 4, BASE + "/more")
    result = await finish(agent, 4)
    assert [row["identity"] for row in result["structured_records"]] == ["Rowan", "Hazel"]
    assert outcome(agent, result)["outcome"] == "verified_complete"


@pytest.mark.parametrize("beyond_preview", ["row", "value"])
async def test_changed_source_is_reconsidered_even_when_the_summary_examples_are_identical(beyond_preview):
    prefix = ("Registration history was transferred from an earlier formal review "
              "and is presented in the public register. ") if beyond_preview == "value" else ""
    others = [("Cherry", LAPSED), ("Aspen", PENDING)] if beyond_preview == "row" else []
    original = [*others, ("Linden", prefix + CURRENT)]
    changed = [*others, ("Linden", prefix + LAPSED)]
    agent = runner()
    await observe(agent, original, 1)
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 1)
    assert retained(agent) == ["Linden"]
    agent = restore(agent)
    prior, update = summarize_structure([group(original), group(changed)])
    scopes = agent.memory["rejected_collection_scopes"]
    assert prior["examples"] == update["examples"]
    assert rejected_group(BASE, prior, scopes)
    assert not rejected_group(BASE, update, scopes)
    await observe(agent, changed, 2)
    assert not retained(agent)
    with pytest.raises(ValueError, match="no qualifying"):
        await finish(agent, 2)
    await observe(agent, [SECOND], 3, BASE + "/additional")
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 3)
    assert retained(agent) == ["Rowan"]


@pytest.mark.parametrize("order", [False, True])
async def test_competing_rows_in_one_group_cannot_leave_a_first_or_last_winner(order):
    agent = await first_page()
    copies = [FIRST, ("Linden", LAPSED)]
    await observe(agent, [*(copies[::-1] if order else copies), SECOND], 2)
    assert list(agent.memory["structured_capture"]["records"]) == ["Rowan"]
    assert retained(agent) == []
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 2)
    assert retained(agent) == ["Rowan"]


async def test_changed_unprojected_facts_on_two_active_pages_remove_only_the_disputed_identity():
    agent = runner()
    await observe(agent, [FIRST, SECOND], 1)
    await observe(agent, [("Linden", PENDING), THIRD], 2, BASE + "?page=2")
    assert set(agent.memory["structured_capture"]["records"]) == {"Rowan", "Hazel"}
    result = await finish(agent, 2)
    assert [row["identity"] for row in result["structured_records"]] == ["Rowan", "Hazel"]
    assert outcome(agent, result)["outcome"] == "verified_complete"
    reordered = runner(json.loads(json.dumps(agent.memory, sort_keys=True)))
    assert outcome(reordered, result)["outcome"] == "verified_complete"
    result["structured_records"][1] = deepcopy(result["structured_records"][0])
    assert outcome(reordered, result)["outcome"] == "unresolved"


@pytest.mark.parametrize("copy", ["Linden", "  LINDEN  ", "Ｌｉｎｄｅｎ"])
async def test_identical_observations_deduplicate_without_splicing_source_citations(copy):
    agent = restore(await first_page())
    await observe(agent, [(copy, CURRENT), FIRST, SECOND], 2, BASE + "/mirror")
    result = await finish(agent, 2)
    records = result["structured_records"]
    assert [row["identity"] for row in records] == [copy, "Rowan"]
    assert all(row["source_url"] == BASE + "/mirror" and row["step_id"] == 2 for row in records)
    agent.memory["completion_digest"] = completion_digest(result)
    assert publishable(result, agent.memory, require_receipt=True)
    assert outcome(restore(agent), result)["outcome"] == "verified_complete"


def test_ambiguous_mapping_cannot_be_hidden_behind_an_earlier_valid_row():
    data = group([FIRST, SECOND, FIRST])
    data["records"][-1]["segments"][1]["truncated"] = True
    capture = RecordCapture(group=1, identity=1, fields=[{"name": "Description", "position": 2}])
    assert list(map_group(data, capture, preserve_context=True)) == ["Rowan"]


@pytest.mark.parametrize("clipped", [False, True])
async def test_incomplete_second_observation_removes_a_qualified_partial_before_any_new_vote(clipped):
    agent = await first_page()
    data = group([FIRST, SECOND])
    if clipped:
        data["records"][0]["segments"][0]["truncated"] = True
    else:
        data["records"][0]["segments"].append({"label": "Name", "value": "Ambiguous heading"})
    agent.controller.observer.structural_groups = {1: data}
    page = {"url": BASE, "record_groups": [{"id": 1}], "http_status": 200}
    agent.capture_records(decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "fields": [{"name": "Name", "position": 1}],
    }), page, agent.controller, 2)
    assert retained(agent) == []
    assert set(agent.memory["structured_capture"]["records"]) == {"Rowan"}


@pytest.mark.parametrize("vote", ["excluded", "unknown"])
async def test_a_disagreeing_vote_on_the_same_facts_survives_interruption(monkeypatch, vote):
    agent = await first_page()
    monkeypatch.setattr(settings(), "agent_classification_batch_rows", 1)
    await observe(agent, [FIRST, SECOND], 2, BASE + "/mirror")
    saved = {}

    async def contrary(kind, payload, schema, **kwargs):
        assert kind == "classify"
        return schema(records=[{"id": 1, "classification": vote, "evidence": 0 if vote == "unknown" else 1}])

    async def interrupt(*_):
        saved.update(deepcopy(agent.memory))
        raise RuntimeError("Stopped between batches")

    agent.checkpoint, agent.ask_model = interrupt, contrary
    with pytest.raises(RuntimeError, match="between batches"):
        await finish(agent, 2)
    agent = runner(saved)
    agent.controller.page = SimpleNamespace(url=BASE + "/mirror")
    assert retained(agent) == []
    with pytest.raises(ValueError, match="1 distinct qualifying"):
        await finish(agent, 2)
    assert retained(agent) == ["Rowan"]


@pytest.mark.parametrize("change", ["history", "route", "active", "partial", "receipt"])
async def test_damaged_checkpoint_cannot_promote_a_disputed_record(change):
    agent = await first_page()
    await observe(agent, [SECOND], 2, BASE + "/other")
    result = await finish(agent, 2)
    agent = restore(agent)
    if change in {"history", "route"}:
        agent.memory.pop("enumeration_review")
        if change == "route":
            agent.memory.pop("execution_route")
    elif change == "active":
        agent.memory["structured_capture"]["records"]["Rowan"]["classification"] = "excluded"
    elif change == "partial":
        agent.memory["research_partial"]["structured_records"][0]["classification"] = "unknown"
    else:
        agent.memory["capture_receipts"].clear()
    assert not consistent(GOAL, agent.memory, result)
    assert outcome(agent, result)["outcome"] == "unresolved"


@pytest.mark.parametrize("change", ["live", "projection", "replace"])
async def test_verifier_cannot_modify_a_live_candidate_after_receiving_its_evidence(change):
    agent = runner()
    await observe(agent, [FIRST, SECOND], 1)
    initial = agent.ask_model

    async def alter(kind, payload, schema, **kwargs):
        result = await initial(kind, payload, schema, **kwargs)
        if kind == "verify":
            if change == "live":
                agent.memory["structured_capture"]["records"]["Linden"]["classification"] = "excluded"
            elif change == "projection":
                payload["captured_records"]["records"].pop("Linden")
            else:
                payload["captured_records"]["records"] = {}
        return result

    agent.ask_model = alter
    with pytest.raises(ValueError, match="history changed|listing changed"):
        await finish(agent, 1)
    assert not retained(agent)


@pytest.mark.parametrize("tampered", [False, True])
async def test_worker_only_publishes_partials_bound_to_unchanged_sources(client, target, monkeypatch, tampered):
    from app.db import AgentTask, transaction
    from app.jobs import claim
    from app.worker import execute

    saved = deepcopy((await first_page()).memory)
    if tampered:
        saved["research_partial"]["evidence"] = deepcopy(saved["research_partial"]["evidence"])
        saved["research_partial"]["evidence"][0]["quote"] = LAPSED

    async def interrupted(self):
        with transaction() as session:
            session.get(AgentTask, self.id).memory = saved
        raise RuntimeError("Interrupted after retaining a candidate")

    monkeypatch.setattr(AgentRunner, "run", interrupted)
    monkeypatch.setattr(settings(), "ai_provider", "local")
    job = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": GOAL}).json()["id"]
    await execute(*claim())
    with transaction() as session:
        result = session.get(AgentTask, job).result
    if tampered:
        assert not result
    else:
        assert [row["identity"] for row in result["structured_records"]] == ["Linden"]


async def test_history_budget_never_forgets_a_withdrawal_to_allow_new_records(monkeypatch):
    agent = await first_page()
    await observe(agent, [("Linden", LAPSED)], 2)
    with pytest.raises(ValueError, match="no qualifying"):
        await finish(agent, 2)
    monkeypatch.setattr(settings(), "agent_collection_max_rows", 1)
    with pytest.raises(ValueError, match="history exceed"):
        await observe(agent, [SECOND], 3)
    with pytest.raises(ValueError, match="history changed"):
        await observe(restore(agent), [FIRST], 4, BASE + "/archive")
