"""An interrupted read should retain only independently evidenced work."""

from copy import deepcopy
import json

import pytest

from app.agent import planning
from app.agent.deliverables import requested_outputs
from test_enumeration_history import local_state, runner  # noqa: F401
from test_output_requirements import observe, finish, adjudicate

QUESTIONS = ["What is the mass of the Granite module?", "When was the Clear Grove library opened?",
             "What is the capacity of the Basin tank?"]
GOAL = " ".join(QUESTIONS)
PAGE = {"url": "https://example.test/archive", "title": "Archive", "headings": []}
ROWS = [{"id": str(i), "step_id": i, "quote": quote, "url": PAGE["url"]}
        for i, quote in enumerate(("The Granite module has a mass of 18 kg.",
                                   "The Clear Grove library opened in 2002.",
                                   "The Basin tank has a capacity of 700 litres."), 1)]


def start(goal=GOAL, criteria=None):
    agent = runner()
    agent.options["success_criteria"] = criteria or [goal]
    agent.objective = goal
    agent.enumeration_mode, agent.research_mode = False, True
    agent.memory["execution_route"] = {"name": "research"}
    return agent


@pytest.mark.parametrize("deterministic", [True, False])
async def test_compound_question_uses_separate_receipts_and_rechecks_the_parent(deterministic):
    agent = start()
    agent.memory["evidence"] = ROWS[:2]
    await agent.prepare_plan(PAGE, deterministic=deterministic)
    plan = agent.memory["planning"]
    assert plan["specification"]["success_criteria"] == [GOAL]
    root, mass, opened, capacity, final = plan["plan"]["subtasks"]
    assert [node["criteria"] for node in (mass, opened, capacity)] == [[q] for q in QUESTIONS]
    assert [node["evidence_ids"] for node in (mass, opened, capacity)] == [["1"], ["2"], []]
    assert plan["active_subtask"] == capacity["id"]
    assert final["criteria"] == [GOAL]
    planning.evaluate(plan, PAGE, ROWS, verified=True, verified_criteria={GOAL: ["1", "2"]})
    assert final["status"] == "pending"
    assert capacity["status"] != "completed"
    planning.evaluate(plan, PAGE, ROWS, verified=True, verified_criteria={GOAL: ["1", "2", "3"]})
    assert final["status"] == "completed"
    assert [node["evidence_ids"] for node in (mass, opened, capacity)] == [["1"], ["2"], ["3"]]


@pytest.mark.parametrize("criteria", [QUESTIONS, [GOAL]])
async def test_json_resume_reopens_only_missing_branch_and_preserves_costs(criteria):
    agent = start(criteria=criteria)
    agent.memory["evidence"] = ROWS
    await agent.prepare_plan(PAGE, deterministic=True)
    saved = json.loads(json.dumps(agent.memory["planning"]))
    root, mass, opened, capacity, final = saved["plan"]["subtasks"]
    opened.update(actions=3, attempts=1)
    planning.restore_contract(saved, deepcopy(saved["specification"]), 25)
    root, mass, opened, capacity, final = saved["plan"]["subtasks"]
    reopened = planning.reconcile_observations(saved, ROWS[::2])
    assert reopened == [opened["id"]]
    assert [mass["status"], capacity["status"]] == ["completed"] * 2
    assert [mass["evidence_ids"], capacity["evidence_ids"]] == [["1"], ["3"]]
    assert opened["actions"] == 3
    assert saved["active_subtask"] == opened["id"]
    planning.replan(saved, TimeoutError("interrupted"), PAGE)
    planning.evaluate(saved, PAGE, ROWS[::2])
    assert saved["active_subtask"] == opened["id"]
    assert mass["status"] == capacity["status"] == "completed"
    assert opened["attempts"] == 2
    assert final["status"] == "pending"


async def test_large_rubric_retains_every_criterion_with_room_for_recovery():
    rules = [f"Demand for year {2000 + n}" for n in range(20)]
    agent = start("Review annual demand.", rules)
    await agent.prepare_plan(PAGE, deterministic=True)
    state = agent.memory["planning"]
    collection = [n for n in state["plan"]["subtasks"] if n["kind"] == "collect"]
    assert 2 <= len(collection) <= 8
    assert [rule for node in collection for rule in node["criteria"]] == rules
    assert all(node["step_budget"] <= 25 for node in collection)
    planning.restore_contract(state, deepcopy(state["specification"]), 25)


async def test_worker_rechecks_repeated_singular_output_commands_even_if_the_verifier_approved():
    agent = await observe("Include Name and Public email.")
    result = await finish(agent, 9)
    assert adjudicate(agent, result)["outcome"] == "verified_complete"
    agent.options["success_criteria"] = ["Return Name. Return District. Show Sector."]
    receipt = adjudicate(agent, result)
    assert receipt["outcome"] != "verified_complete"
    assert "required_fields" in receipt["missing"]


def test_separate_commands_and_exclusions_are_not_projected_as_columns():
    assert requested_outputs("Find 4 firms. Return Name. Show Sector. Do not show Region.").fields == {"name", "sector"}
    assert requested_outputs("Find 4 firms. Include Name and Sector, excluding Region.").fields == {"name", "sector"}
    assert not requested_outputs("Find 4 firms. Provide a report. Return all results.").fields


@pytest.mark.parametrize("instruction,missing", [
    ("Prepare a personalized draft for each vendor. Do not send.", "drafts"),
    ("Provide a report for each vendor.", "report"),
    ("Include Name and Region for each vendor.", "required_fields"),
])
def test_per_record_work_without_a_quantity_cannot_be_replaced_with_free_text(instruction, missing):
    from types import SimpleNamespace

    from app.agent.outcomes import receipt_for

    task = SimpleNamespace(objective="Identify eligible vendors.", options={"success_criteria": [instruction]}, memory={})
    job = SimpleNamespace(snapshot={}, execution_state={})
    result = {"claims": [{"text": "Finished", "evidence_ids": ["x"]}]}
    receipt = receipt_for(task, job, result, publishable=True)
    assert receipt["outcome"] != "verified_complete" and missing in receipt["missing"]


def test_standalone_writing_and_explicit_exclusions_remain_text_tasks():
    from app.agent.deliverables import missing_outputs

    for goal in ("Prepare a draft message.", "Find vendors. Do not draft an email for each vendor."):
        assert not missing_outputs(goal, [], {}, {})


def test_field_requests_in_separate_success_criteria_are_all_required():
    assert requested_outputs("Find 4 firms.", ["Show District.", "Provide Sector."]).fields == {"district", "sector"}
    assert requested_outputs("Find 4 firms. Include Name. Show City.").fields == {"name", "city"}


@pytest.mark.parametrize("goal", [
    "What is the mass of East Basin? When was it opened?",
    "What is the mass of East Basin? Send it to the owner.",
    "What is the mass of East Basin? What is the mass of East Basin?",
])
async def test_dependent_or_mixed_requests_do_not_gain_new_branches(goal):
    agent = start(goal)
    await agent.prepare_plan(PAGE, deterministic=True)
    state = agent.memory["planning"]
    assert [n["kind"] for n in state["plan"]["subtasks"]] == ["research", "collect", "verify"]


@pytest.mark.parametrize("answered", [1, 2, 3])
async def test_publication_rechecks_all_of_the_approved_branches(answered):
    from app.agent.claim_review import completion_digest, publishable

    agent = start()
    evidence = [dict(row, verification_status="verified") for row in ROWS]
    agent.memory["evidence"] = evidence
    await agent.prepare_plan(PAGE, deterministic=True)
    ids = [r["id"] for r in evidence]
    planning.evaluate(agent.memory["planning"], PAGE, evidence, verified=True, verified_criteria={GOAL: ids})
    # Simulate losing a branch from the delivered answer after planning.
    # All underlying observations and a positive aggregate vote survive.
    claims = [{"text": row["quote"], "evidence_ids": [row["id"]]} for row in evidence[:answered]]
    checks = [{"criterion": GOAL, "met": True, "evidence_ids": ids}]
    result = {"claims": claims, "verification": {"complete": True, "checks": checks}, "evidence": evidence}
    agent.memory["completion_digest"] = completion_digest(result)
    assert publishable(result, agent.memory, require_receipt=True) is (answered == 3)


@pytest.mark.parametrize("field", ["District", "Sector", "Fee"])
async def test_singular_per_record_commands_require_their_own_observed_columns(field):
    agent = await observe(f"Return Name. Show {field} for each tutor.")
    with pytest.raises(ValueError, match="required_fields"):
        await finish(agent, 9)


async def test_per_record_commands_with_all_observed_fields_can_complete():
    agent = await observe("Return Name. Show Fee for each tutor.", selected=(1, 4))
    result = await finish(agent, 9)
    assert adjudicate(agent, result)["outcome"] == "verified_complete"


@pytest.mark.parametrize("criterion", [
    "Include Name, excluding public email.", "Return Name. Do not include Public email.",
    "Return Name, excluding Fee.", "Include Name. Omit email.",
])
async def test_excluded_columns_never_enter_the_verified_capture_or_its_excerpts(criterion):
    agent = await observe(criterion, selected=(1, 3, 4))
    result = await finish(agent, 9)
    assert adjudicate(agent, result)["outcome"] == "verified_complete"
    forbidden = "Fee" if "Fee" in criterion else "Public email"
    assert all(forbidden not in row["fields"] for row in result["structured_records"])
    if forbidden == "Public email":
        assert "@" not in json.dumps(result["structured_records"] + result["evidence"])


async def test_publication_applies_column_exclusions_against_an_earlier_positive_vote():
    agent = await observe("Include Name and Public email.")
    result = await finish(agent, 9)
    agent.options["success_criteria"] = ["Include Name, excluding public email."]
    receipt = adjudicate(agent, result)
    assert receipt["outcome"] != "verified_complete" and "excluded_fields" in receipt["missing"]


@pytest.mark.parametrize("instruction", [
    "Return Name. Show Postal Code for each tutor.", "Return Name. Show Fee per tutor.",
    "Show Postal Code per tutor.", "Return Name. Show Fee per teaching professional.",
])
async def test_per_subject_projection_with_explicit_scope_rejects_missing_values(instruction):
    agent = await observe(instruction)
    with pytest.raises(ValueError, match="required_fields"):
        await finish(agent, 9)


@pytest.mark.parametrize("criterion", [
    "Return Name. Do not include Fee or Public email.", "Include Name, excluding Fee, Public email.",
    "Include Name, excluding Fee, or Public email.",
])
async def test_coordinated_exclusions_preserve_only_the_allowed_columns(criterion):
    outputs = requested_outputs(criterion)
    assert outputs.fields == {"name"} and outputs.excluded == {"fee", "public email"}
    agent = await observe(criterion, selected=(1, 3, 4))
    result = await finish(agent, 9)
    assert adjudicate(agent, result)["outcome"] == "verified_complete"
    assert all(set(row["fields"]) == {"Name"} for row in result["structured_records"])
    assert "@" not in json.dumps(result["structured_records"] + result["evidence"])
