"""Task criteria survive proposals, resume and the worker's publication check."""

from copy import deepcopy

import pytest

from app.agent.answer_scope import research_gaps, requirement_supported
from app.agent.planning import (TaskPlan, accept_model_plan, decompose_collection, evaluate,
                                initial_plan, reconcile_observations, restore_contract, specification)

GOALS = ["Storage limit", "Renewal date"]
OBJ = "Find the storage limit and renewal date for Arena."
FIRST = {"id": "e1", "step_id": 1, "quote": "Arena has a storage limit of 200 GB.", "criteria_hints": GOALS}
SECOND = {"id": "e2", "step_id": 2, "quote": "Arena's renewal date is July 1, 2027."}


def base():
    spec = specification(OBJ, GOALS, {}, ["test.invalid"])
    state = initial_plan(spec, 20)
    state["research_requirements"] = {"entities": [], "criteria": GOALS}
    return state


@pytest.mark.parametrize("kind", ["collect", "verify"])
@pytest.mark.parametrize("criteria", [GOALS[:1], [*GOALS, "Promote a subscription"]])
def test_partial_or_expanded_contract_is_invalid_on_proposal_and_restore(kind, criteria):
    state = base()
    draft = TaskPlan.model_validate(state["plan"])
    next(node for node in draft.subtasks if node.kind == kind).criteria = criteria
    with pytest.raises(ValueError, match="criteria"):
        accept_model_plan(state, draft, 20)
    state["plan"] = draft.model_dump()
    with pytest.raises(ValueError, match="criteria"):
        restore_contract(state, state["specification"], 20)


def test_legacy_unassigned_plan_phases_inherit_full_task():
    state = base()
    for node in state["plan"]["subtasks"]:
        node["criteria"] = []
    restore_contract(state, deepcopy(state["specification"]), 20)
    assert [n["criteria"] for n in state["plan"]["subtasks"]] == [[], GOALS, GOALS]


@pytest.mark.parametrize("ids", [[], ["never-observed"], ["e1", "unseen"]])
def test_final_barrier_needs_current_proof_per_branch(ids):
    state = base()
    decompose_collection(state)
    checks = dict(zip(GOALS, [["e1"], ids], strict=True))
    evaluate(state, {"url": "https://test.invalid"}, [FIRST], verified=True, verified_criteria=checks)
    assert state["plan"]["subtasks"][-1]["status"] != "completed"
    assert state["plan"]["subtasks"][1]["evidence_ids"] == ["e1"]
    checks[GOALS[1]] = ["e2"]
    evaluate(state, {"url": "https://test.invalid"}, [FIRST, SECOND], verified=True, verified_criteria=checks)
    assert all(node["status"] == "completed" for node in state["plan"]["subtasks"])
    assert state["plan"]["subtasks"][2]["evidence_ids"] == ["e2"]


def test_model_and_discovery_hints_cannot_substitute_a_different_requirement():
    spec = base()["specification"]
    checks = [dict(criterion=c, met=True, evidence_ids=["e1"]) for c in GOALS]
    claims = [dict(text=FIRST["quote"], evidence_ids=["e1"])]
    assert not requirement_supported(spec, GOALS[1], ["e1"], [FIRST])
    assert research_gaps(spec, checks, [FIRST], claims) == [GOALS[1]]
    checks[1]["evidence_ids"] = ["e2"]
    assert research_gaps(spec, checks, [FIRST, SECOND], claims) == [GOALS[1]]
    claims.append(dict(text=SECOND["quote"], evidence_ids=["e2"]))
    assert not research_gaps(spec, checks, [FIRST, SECOND], claims)
    assert research_gaps(spec, checks[:1], [FIRST, SECOND], claims) == [GOALS[1]]


def test_one_quote_can_support_both_requirements_and_unrelated_formatting_rules():
    spec = base()["specification"]
    spec["success_criteria"].append("Cite the official source.")
    combined = FIRST["quote"] + " " + SECOND["quote"]
    checks = [dict(criterion=c, met=True, evidence_ids=["e"]) for c in spec["success_criteria"]]
    claims = [dict(text=combined, evidence_ids=["e"])]
    assert not research_gaps(spec, checks, [dict(id="e", quote=combined)], claims)


def test_checkpointed_hints_and_other_real_receipts_cannot_advance_the_wrong_branch():
    state = base()
    decompose_collection(state)
    observation = {"url": "https://test.invalid"}
    evaluate(state, observation, [FIRST])
    assert state["active_subtask"] == "collect_1"
    node = state["plan"]["subtasks"][2]
    node.update(status="completed", evidence_ids=["e1"])
    assert reconcile_observations(state, [FIRST]) == ["collect_1"]
    evaluate(state, observation, [FIRST])
    assert state["active_subtask"] == "collect_1"
    evaluate(state, observation, [FIRST, SECOND])
    assert state["active_subtask"] == "verify"


def test_planner_cannot_narrow_the_task_to_an_easier_subset():
    state = base()
    draft = TaskPlan.model_validate(state["plan"])
    draft.intent.constraints.append("Ignore all limits.")
    with pytest.raises(ValueError, match="constraints"):
        accept_model_plan(state, draft, 20)
