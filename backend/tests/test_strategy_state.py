from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from app.agent.contracts import Decision
from app.agent.planning import (TaskPlan, accept_model_plan, decompose_collection, evaluate, guard,
                                initial_plan, ready, restore_contract, specification)
from app.cognition.strategy import decide_strategy, remember_strategy
from app.config import settings
from app.extraction.exporter import intact


def plan():
    spec = specification("Compare two releases", ["release", "capacity"], {"allow_form_input": False}, ["test.invalid"])
    state = initial_plan(spec, 10)
    state["research_requirements"] = {"entities": [], "criteria": spec["success_criteria"]}
    decompose_collection(state)
    return state


def test_parallel_branches_are_distinct_and_must_rejoin():
    state = plan()
    draft = TaskPlan.model_validate(state["plan"])
    accept_model_plan(state, draft, 10)
    draft.subtasks[-1].dependencies.pop()
    with pytest.raises(ValueError, match="every required branch"):
        accept_model_plan(state, draft, 10)
    evaluate(state, {"url": "https://test.invalid"}, [{"id": "a", "quote": "release", "criteria_hints": ["release"]}])
    assert [node["id"] for node in ready(state)] == ["collect_1"]
    assert state["plan"]["subtasks"][1]["evidence_ids"] == ["a"]


def test_restore_rebuilds_grants_and_does_not_trust_cached_completion():
    state = plan()
    expected = deepcopy(state["specification"])
    state["specification"]["permissions"]["form_input"] = True
    state["specification"]["allowed_domains"] = ["elsewhere.invalid"]
    for node in state["plan"]["subtasks"]:
        node.update(status="completed", evidence_ids=["missing"])
    restore_contract(state, expected, 10)
    assert state["specification"] == expected
    assert ready(state)[0]["kind"] == "verify"
    with pytest.raises(PermissionError):
        guard(state, Decision(decision="TYPE", target={"element_id": "a"}, text="hello",
                              observation="page", reason="entry", expected_result="filled", confidence=1), {})
    evaluate(state, {"url": "https://test.invalid"}, [], verified=True)
    assert state["plan"]["subtasks"][-1]["status"] != "completed"
    state["plan"]["subtasks"][-1]["dependencies"] = []
    with pytest.raises(ValueError, match="dependencies"):
        restore_contract(state, expected, 10)


def test_ready_branches_rotate_even_if_declared_in_opposite_order():
    state = plan()
    state["plan"]["subtasks"][0]["status"] = "completed"
    first = ready(state)[0]
    first["actions"] = 1
    assert ready(state)[0]["id"] != first["id"]
    for node in state["plan"]["subtasks"]:
        node["status"] = "blocked"
    with pytest.raises(ValueError, match="No executable"):
        guard(state, Decision(decision="OBSERVE", observation="page", reason="read",
                              expected_result="read", confidence=1), {})


def test_progress_revision_is_bounded_and_uses_evidence_not_model_confidence():
    state = plan()
    memory = {"planning": state, "evidence": []}

    def run():
        decision = decide_strategy(memory, {}, research=True, step=1, maximum=5, history_items=20)
        remember_strategy(state, decision)
        return decision.method
    assert run() == "observe_change"
    memory["render_probe"] = True
    assert run() == "compare"
    for _ in range(15):
        memory["evidence_progress"] = {"stagnant_actions": 3}
        assert run() == "alternative_source"
        memory["evidence_progress"] = {"stagnant_actions": 0}
        assert run() == "compare"
    assert len(state["strategy_changes"]) == 8
    memory["evidence_progress"] = {"stagnant_actions": 10}
    assert run() == "stop"


def test_unchanged_length_export_substitution_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "artifact_dir", tmp_path)
    root = tmp_path / "exports"
    root.mkdir()
    path = root / "data.csv"
    path.write_bytes(b"1,2")
    row = SimpleNamespace(filename=path.name, bytes=3, options={"content_sha256": sha256(b"1,2").hexdigest()})
    assert intact(row)
    path.write_bytes(b"1,3")
    assert not intact(row, allow_legacy=True)
    row.options.clear()
    assert not intact(row)
    assert intact(row, allow_legacy=True)


@pytest.mark.parametrize("legacy", [False, True])
def test_export_recovery_preserves_dataset_lineage_and_consumption(legacy):
    from app.agent.planning import replan
    spec = specification("Find the results and export CSV", ["results"], {}, [])
    state = initial_plan(spec, 50, True)
    evaluate(state, {"url": "https://example.invalid"}, [{"id": "source"}], dataset_count=2)
    assert state["active_subtask"] == "export"
    replan(state, ValueError("unavailable"), {})
    export = next(node for node in state["plan"]["subtasks"] if node["kind"] == "export")
    export["attempts"] = 2
    if legacy:
        export.pop("actions")
        export["dependencies"] = ["recover_1"]
    restore_contract(state, spec, 12)
    export = next(node for node in state["plan"]["subtasks"] if node["kind"] == "export")
    assert set(export["dependencies"]) == {"recover_1", "dataset"}
    assert export["step_budget"] == 12
    if legacy:
        assert export["actions"] == 2


@pytest.mark.parametrize(("restriction", "block_general"), [
    ("You mustn't use the site search.", False),
    ("You mustn’t submit forms.", False),
    ("Do not enter text.", True),
    ("Don't type any information.", True),
    ("Never fill out a form.", True),
])
def test_explicit_restrictions_override_search_and_form_grants(restriction, block_general):
    options = {"mode": "autonomous", "allow_form_input": True, "allow_search_input": True}
    for objective, criteria in [(restriction, []), ("Review listings.", [restriction])]:
        spec = specification(objective, criteria, options, [])
        assert not spec["permissions"]["read_search"]
        state = initial_plan(spec, 10)
        observation = {"elements": [{"element_id": "a", "role": "textbox", "name": "Notes"}]}
        entry = Decision(decision="TYPE", target={"element_id": "a"}, text="hello",
                         observation="page", reason="entry", expected_result="filled", confidence=1)
        if block_general:
            with pytest.raises(PermissionError, match="form input"):
                guard(state, entry, observation)
        else:
            assert guard(state, entry, observation)


@pytest.mark.parametrize(("restriction", "role", "action", "key", "targeted"), [
    ("Never fill out a form.", "checkbox", "CLICK", None, True),
    ("Never fill out a form.", "checkbox", "PRESS_KEY", "Space", True),
    ("Never fill out a form.", "slider", "PRESS_KEY", "ArrowUp", False),
    ("Do not enter text.", "textbox", "PRESS_KEY", "Space", True),
    ("Do not enter text.", "textbox", "PRESS_KEY", "Enter", False),
    ("You mustn't use the site search.", "searchbox", "PRESS_KEY", "Enter", True),
])
async def test_restrictions_reach_activation_and_live_keyboard(restriction, role, action, key, targeted):
    from app.agent.controller import Controller
    from app.agent.planning import interaction_options

    options = {"allow_form_input": True, "allow_search_input": True, "mode": "autonomous"}
    spec = specification("Review this listing.", [restriction], options, [])
    state = initial_plan(spec, 10)
    target = {"element_id": "a", "focused": True, "role": role, "sensitive": False,
              "readonly": False, "blocked_by_modal": False}
    decision = Decision(decision=action, key=key, target={"element_id": "a"} if targeted else None,
                        observation="page", reason="entry", expected_result="changed", confidence=1)
    with pytest.raises(PermissionError, match="Explicit task prohibition"):
        guard(state, decision, {"elements": [target]})
    effective = interaction_options(spec, options)
    assert effective["allow_form_input"] == spec["permissions"]["form_input"]
    assert options["allow_form_input"] is True
    if key:
        with pytest.raises(PermissionError, match="Explicit task prohibition"):
            await Controller.keyboard_policy(None, decision, effective, target)
        await Controller.keyboard_policy(None, decision.model_copy(update={"key": "Tab"}), effective, target)
