from copy import deepcopy

import pytest

from app.agent.adaptation import recommend, progress
from app.agent.planning import (decompose_collection, evaluate, initial_plan, reconcile_observations,
                                restore_contract, specification)
from app.cognition.strategy import decide_strategy, remember_strategy


@pytest.mark.parametrize("signals, expected", [
    (dict(verified=True), "finish"),
    (dict(verified=True, contradictions=True), "verify"),
    (dict(failure="authorization", verified=True), "seek_authorization"),
    (dict(failure="uncertain_effect", steps_left=0), "reconcile"),
    (dict(failure="timeout"), "backoff"),
    (dict(failure="rate_limit", stagnant_steps=2), "revise"),
    (dict(coverage=float("nan")), "stop"),
    (dict(failure="stale_element"), "reobserve"),
    (dict(failure="provider"), "switch_provider"),
    (dict(failure="invalid_response"), "revise"),
    (dict(failure="crash"), "restore"),
    (dict(steps_left=1, evidence_count=1), "verify"),
    (dict(coverage=0.2), "gather"),
    (dict(complexity=4), "decompose"),
    (dict(complexity=1), "direct"),
    (dict(failure="unsupported", alternatives=["finish", "post()", "read_source"]), "read_source"),
    (dict(failure="permanent", alternatives=["read_source"], failed_strategies=["read_source"]), "stop"),
    (dict(stagnant_steps=10, alternatives=["alternative_source"]), "stop"),
    (dict(needs_model=True, requests_left=0), "stop"),
])
def test_recovery_precedence_and_bounded_options(signals, expected):
    assert recommend({"steps_left": 4, "requests_left": 1, **signals})["strategy"] == expected


def make_plan(dataset=False):
    options = {"output_format": "csv"} if dataset else {}
    spec = specification("Compare services", ["price", "availability"], options, ["site.invalid"])
    return initial_plan(spec, 10, dataset)


def test_observation_repeat_content_churn_and_checkpointed_budgets():
    state = make_plan()
    memory = {"planning": state, "adaptive_budget": {"max_model_calls": 0},
              "evidence": [{"id": "a", "quote": "Rate 21"}]}
    for step in range(1, 6):
        memory["evidence"].append({"id": str(step), "quote": "  RATE    21 ", "url": f"https://site.invalid/{step}"})
        decision = decide_strategy(memory, {}, research=True, step=step, maximum=12, history_items=0)
        remember_strategy(state, decision)
        old_progress = deepcopy(state["observed_progress"])
        methods = deepcopy(state["methods"])
        progress(memory, step=step, remaining=12-step+1, research=True, controls=0)
        assert state["observed_progress"] == old_progress
        assert state["methods"] == methods
    assert state["observed_progress"]["current"]["observations"] == 1
    assert state["adaptation"]["requests_left"] == 0
    assert decision.method == "alternative_source"
    memory["research_coverage"] = {"criteria": {"price": ["a"]}}
    change = progress(memory, step=6, remaining=7, research=True, controls=0)
    assert "criteria" in state["observed_progress"]["gains"]
    assert change["stagnation"] == 0
    memory["research_coverage"]["criteria"].clear()
    progress(memory, step=7, remaining=6, research=True, controls=0)
    memory["research_coverage"]["criteria"] = {"price": ["a"]}
    assert progress(memory, step=8, remaining=5, research=True, controls=0)["stagnation"] == 2


def test_unrelated_quotes_do_not_delay_alternative_indefinitely():
    memory = {"planning": make_plan(), "evidence": []}
    for step in range(1, 6):
        memory["evidence"].append({"id": str(step), "quote": str(step)})
        choice = decide_strategy(memory, {}, research=True, step=step, maximum=12, history_items=0)
    assert choice.method == "alternative_source"
    assert memory["planning"]["observed_progress"]["coverage_stalls"] == 4


def test_unproductive_new_archive_rows_do_not_exhaust_the_entire_task_budget():
    state = make_plan()
    memory = {"planning": state, "evidence": [], "research_coverage": {"criteria": {"price": ["start"]}}}
    page = {"elements": [{"actionable": True}]}
    methods = []
    for step in range(1, 23):
        memory["evidence"].append({"quote": f"The new price archive page {step}."})
        strategy = decide_strategy(memory, page, research=True, step=step, maximum=25, history_items=0)
        methods.append(strategy.method)
        remember_strategy(state, strategy)
        if strategy.method == "observe_change":
            memory["render_probe"] = True
        if strategy.method == "stop":
            break
    assert methods.count("alternative_source") == 3
    assert methods.count("observe_change") == 1
    assert methods[-1] == "stop" and len(methods) == 11
    assert state["methods"]["alternative_source"] == {"attempts": 3, "gains": 0}
    assert state["observed_progress"]["current"]["observations"] == 11
    assert not state["observed_progress"]["advanced"]


def test_new_branch_support_resets_recovery_while_a_change_in_url_does_not():
    state = make_plan()
    memory = {"planning": state, "evidence": [], "research_coverage": {"criteria": {}}}
    for step in range(1, 11):
        memory["evidence"].append({"quote": str(step), "url": f"https://site.invalid/{step}"})
        progress(memory, step=step, remaining=30-step, research=True, controls=1)
    assert state["adaptation"]["stagnation"] == 9
    memory["research_coverage"]["criteria"]["availability"] = ["new"]
    revised = progress(memory, step=11, remaining=19, research=True, controls=1)
    assert revised["stagnation"] == 0 and revised["strategy"] != "stop"


def test_rejected_proposals_do_not_reset_the_failure_cap_via_a_strategy_change():
    state = make_plan()
    memory = {"planning": state, "evidence": []}
    for step in range(1, 6):
        if step > 2:
            state["last_failed_step"] = step - 1
        decision = decide_strategy(memory, {"elements": [{"actionable": True}]}, research=True, step=step,
                                   maximum=10, history_items=0)
        remember_strategy(state, decision)
    assert state["observed_progress"]["stagnation"] == 1
    assert sum(stats["attempts"] for stats in state["methods"].values()) == 1
    assert decision.method != "alternative_source"


def test_restored_dependencies_recheck_sources_and_preserve_consumption():
    state = make_plan(dataset=True)
    rows = [{"id": "a", "step_id": 1, "quote": "Price 100"}]
    evaluate(state, {"url": "https://site.invalid"}, rows, dataset_count=12, artifact=True)
    nodes = state["plan"]["subtasks"]
    assert nodes[-2]["status"] == "completed"
    nodes[-2].update(attempts=2, actions=5)
    restore_contract(state, deepcopy(state["specification"]), 10)
    with pytest.raises(ValueError, match="substituted observation"):
        reconcile_observations(state, [{**rows[0], "quote": "Price 50"}])
    with pytest.raises(ValueError, match="Duplicate observation"):
        reconcile_observations(state, rows + rows)
    assert reconcile_observations(state, rows, dataset_count=12, artifact=False) == ["export"]
    nodes = state["plan"]["subtasks"]
    assert nodes[-2]["attempts"] == 2 and nodes[-2]["actions"] == 5
    assert nodes[-3]["status"] == "completed"
    assert "dataset" in reconcile_observations(state, [], dataset_count=12, artifact=True)
    assert all(node["status"] != "completed" for node in nodes)


def test_checkpoint_preserves_verified_branch_when_a_sibling_needs_more_work():
    state = make_plan()
    state["research_requirements"] = {"entities": [], "criteria": ["price", "availability"]}
    decompose_collection(state)
    rows = [{"id": "a", "quote": "Price 10", "criteria_hints": ["price"]}]
    evaluate(state, {"url": "https://site.invalid"}, rows)
    restore_contract(state, deepcopy(state["specification"]), 10)
    assert not reconcile_observations(state, rows)
    assert state["plan"]["subtasks"][1]["status"] == "completed"
    assert state["plan"]["subtasks"][2]["status"] != "completed"
