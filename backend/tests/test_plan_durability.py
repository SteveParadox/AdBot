"""Live dependency invalidation and public status of interrupted plan snapshots."""

from copy import deepcopy
import time

import pytest

from app.agent.contracts import Decision
from app.agent.planning import (TaskPlan, accept_model_plan, decompose_collection, evaluate, guard, initial_plan,
                                reconcile_observations, replan, restore_contract, specification)
from app.db import AgentTask, Job, transaction
from app.jobs import claim, recover_expired


GOAL = "Find the capacity and price of the Alto carrier."
RULES = ["Capacity", "Price"]
PAGE = {"url": "https://archive.invalid/catalog"}
ROWS = [
    {"id": "a", "quote": "Alto carrier capacity is 70 litres.", "step_id": 1, **PAGE},
    {"id": "b", "quote": "Alto carrier price is €44.", "step_id": 2, **PAGE},
]


def split_plan():
    state = initial_plan(specification(GOAL, RULES, {}, ["archive.invalid"]), 8)
    state["research_requirements"] = {"entities": [], "criteria": RULES}
    decompose_collection(state)
    return state


def action(kind, branch=None):
    return Decision(decision=kind, subtask_id=branch, observation="Current listing", confidence=1,
                    reason="Continue the requested workflow", expected_result="Progress on the current branch")


def assert_selection(state, selected, ready):
    assert state["active_subtask"] == selected
    assert set(state["ready_subtasks"]) == set(ready)
    active = [n["id"] for n in state["plan"]["subtasks"] if n["status"] == "active"]
    assert active == ([selected] if selected else [])


@pytest.mark.parametrize("reviewed", [False, True])
def test_live_evidence_loss_reopens_only_affected_branch_and_descendants(reviewed):
    state = split_plan()
    evaluate(state, PAGE, ROWS[:1])
    guard(state, action("OBSERVE", "collect_1"), PAGE)
    evaluate(state, PAGE, ROWS, verified=reviewed, verified_criteria={"Capacity": ["a"], "Price": ["b"]})
    root, kept, missing, check = state["plan"]["subtasks"]
    assert missing["status"] == "completed"
    state["plan"]["subtasks"].reverse()
    for _ in range(2):
        evaluate(state, PAGE, ROWS[:1])
        assert_selection(state, "collect_1", ["collect_1"])
        assert root["evidence_ids"] == kept["evidence_ids"] == ["a"]
        assert root["status"] == kept["status"] == "completed"
        assert missing["evidence_ids"] == check["evidence_ids"] == []
        assert missing["outcome"] == check["outcome"] == ""
        assert check["status"] == "pending"
        assert (missing["actions"], missing["attempts"], missing["step_budget"]) == (1, 1, 8)
        assert set(state["observation_receipts"]) == {"a"}
    with pytest.raises(ValueError, match="dependencies"):
        guard(state, action("OBSERVE", "verify"), PAGE)
    evaluate(state, PAGE, [ROWS[0], dict(ROWS[1], id="new", step_id=3)])
    assert_selection(state, "verify", ["verify"])
    assert missing["evidence_ids"] == ["new"]
    assert missing["actions"] == 1


@pytest.mark.parametrize("duplicate", [False, True])
def test_live_evidence_checks_identity_before_updating_receipts(duplicate):
    state = split_plan()
    evaluate(state, PAGE, ROWS)
    checkpoint = deepcopy(state)
    changed = [*ROWS, ROWS[0]] if duplicate else [ROWS[0], dict(ROWS[1], step_id=3)]
    with pytest.raises(ValueError, match="Duplicate|substituted"):
        evaluate(state, PAGE, changed)
    assert state == checkpoint


def test_live_dependency_loss_prevents_export_or_verification_without_resetting_charges():
    state = initial_plan(specification("Export the carriers as CSV", [], {}, ["archive.invalid"]), 8, True)
    evaluate(state, PAGE, ROWS, dataset_count=1)
    guard(state, action("OBSERVE", "export"), PAGE)
    evaluate(state, PAGE, ROWS, dataset_count=1, artifact=True)
    assert_selection(state, "verify", ["verify"])
    evaluate(state, PAGE, ROWS, dataset_count=0, artifact=True)
    assert_selection(state, "dataset", ["dataset"])
    with pytest.raises(ValueError, match="dependencies"):
        guard(state, action("OBSERVE", "export"), PAGE)
    evaluate(state, PAGE, ROWS, dataset_count=1, artifact=True)
    assert_selection(state, "verify", ["verify"])
    evaluate(state, PAGE, ROWS, dataset_count=1, artifact=True, source_verified=False)
    assert_selection(state, "research", ["research"])
    assert all(n["status"] != "completed" for n in state["plan"]["subtasks"])
    assert next(n for n in state["plan"]["subtasks"] if n["kind"] == "export")["actions"] == 1


def test_checkpoint_active_pointer_follows_retry_and_denial():
    state = split_plan()
    evaluate(state, PAGE, ROWS[:1])
    replan(state, TimeoutError("read interrupted"), PAGE)
    assert_selection(state, "recover_1", ["recover_1"])
    restore_contract(state, deepcopy(state["specification"]), 8)
    reconcile_observations(state, ROWS[:1])
    evaluate(state, PAGE, ROWS[:1])
    assert_selection(state, "collect_1", ["collect_1"])
    replan(state, PermissionError("not authorized"), PAGE)
    assert_selection(state, None, [])
    evaluate(state, PAGE, ROWS)
    assert_selection(state, None, [])
    assert next(n for n in state["plan"]["subtasks"] if n["id"] == "collect_1")["status"] == "blocked"


def test_explicit_alternative_moves_the_single_active_marker():
    state = split_plan()
    state.pop("research_requirements")
    evaluate(state, PAGE, [])
    assert_selection(state, "collect_0", ["collect_0", "collect_1"])
    guard(state, action("OBSERVE", "collect_1"), PAGE)
    assert_selection(state, "collect_1", ["collect_0", "collect_1"])


def test_premature_export_does_not_spend_collection_actions():
    spec = specification(GOAL, RULES, {"output_format": "csv"}, ["archive.invalid"])
    state = initial_plan(spec, 8, True)
    evaluate(state, PAGE, [])
    assert_selection(state, "collect", ["collect"])
    with pytest.raises(ValueError, match="dependencies"):
        guard(state, action("EXPORT_DATASET"), PAGE)
    assert not any(node["actions"] for node in state["plan"]["subtasks"])


def test_export_cannot_spend_a_parallel_collection_budget():
    spec = specification(GOAL, RULES, {"output_format": "csv"}, ["archive.invalid"])
    state = initial_plan(spec, 8, True)
    draft = TaskPlan.model_validate(state["plan"])
    _, collect, _, export, barrier = draft.subtasks
    collect.criteria = RULES[:1]
    other = collect.model_copy(update={"id": "other", "criteria": RULES[1:]})
    draft.subtasks.insert(2, other)
    barrier.dependencies.append(other.id)
    export.step_budget = 1
    accept_model_plan(state, draft, 8)
    state["research_requirements"] = {"entities": [], "criteria": RULES}
    evaluate(state, PAGE, ROWS[:1], dataset_count=1)
    assert_selection(state, "other", ["other", "export"])
    with pytest.raises(ValueError, match="subtask"):
        guard(state, action("EXPORT_DATASET", "other"), PAGE)
    assert guard(state, action("EXPORT_DATASET"), PAGE)["id"] == "export"
    restore_contract(state, deepcopy(spec), 8)
    reconcile_observations(state, ROWS[:1], dataset_count=1)
    evaluate(state, PAGE, ROWS[:1], dataset_count=1)
    with pytest.raises(ValueError, match="budget exhausted"):
        guard(state, action("EXPORT_DATASET"), PAGE)
    actions = {node["id"]: node["actions"] for node in state["plan"]["subtasks"]}
    assert actions["export"] == 1 and actions["other"] == 0


def submit(client, target):
    created = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": "List all products."})
    assert created.status_code == 201, created.text
    return created.json()["id"]


@pytest.mark.parametrize("status", ["failed", "cancelled", "paused", "waiting_user", "running"])
def test_public_plan_reflects_execution_without_rewriting_the_checkpoint(client, target, status):
    identifier = submit(client, target)
    with transaction() as session:
        job = session.get(Job, identifier)
        job.status, job.lease_until = status, time.time() + 90
        job.execution_state = {**job.execution_state, "worker_started": True}
        task = session.get(AgentTask, identifier)
        state = deepcopy(task.memory["planning"])
        evaluate(state, PAGE, ROWS)
        guard(state, action("OBSERVE", "verify"), PAGE)
        task.memory = {**task.memory, "planning": state}
    data = client.get(f"/api/agent/tasks/{identifier}").json()
    plan = data["planning"]
    assert plan == data["memory"]["planning"]
    assert plan["plan"]["subtasks"][:-1] == state["plan"]["subtasks"][:-1]
    assert plan["plan"]["subtasks"][-1]["actions"] == 1
    if status == "running":
        assert_selection(plan, "verify", ["verify"])
    else:
        assert_selection(plan, None, [])
    with transaction() as session:
        assert session.get(AgentTask, identifier).memory["planning"] == state


@pytest.mark.parametrize("confirmed", [True, False])
def test_staged_verdict_in_result_only_shows_verified_when_job_confirmed(client, target, confirmed):
    identifier = submit(client, target)
    with transaction() as session:
        job = session.get(Job, identifier)
        job.status = "completed" if confirmed else "failed"
        task = session.get(AgentTask, identifier)
        state = deepcopy(task.memory["planning"])
        evaluate(state, PAGE, ROWS, verified=True)
        task.result = {"verification": {"complete": True}, "planning": state}
        task.memory = {**task.memory, "planning": state}
    data = client.get(f"/api/agent/tasks/{identifier}").json()
    assert data["result"]["planning"] == data["planning"] == data["memory"]["planning"]
    node = data["planning"]["plan"]["subtasks"][-1]
    assert (node["status"] == "completed") is confirmed
    assert (node["outcome"] == "Verified completion") is confirmed
    assert (data["execution"]["assessment"]["outcome"] == "verified") is confirmed
    with transaction() as session:
        assert session.get(AgentTask, identifier).result["planning"] == state


def test_new_claim_does_not_activate_an_interrupted_selection_before_worker_start(client, target):
    identifier = submit(client, target)
    assert claim()[0] == identifier
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        state = deepcopy(task.memory["planning"])
        evaluate(state, PAGE, ROWS)
        task.memory = {**task.memory, "planning": state}
        job = session.get(Job, identifier)
        job.execution_state = {**job.execution_state, "worker_started": True}
        job.lease_until = time.time() - 1
    recover_expired()
    assert claim()[0] == identifier
    data = client.get(f"/api/agent/tasks/{identifier}").json()
    assert data["status"] == "running"
    assert_selection(data["planning"], None, [])
    with transaction() as session:
        assert session.get(AgentTask, identifier).memory["planning"] == state


def test_lease_expiry_requeue_then_cancellation_never_advertise_a_running_verifier(client, target):
    identifier = submit(client, target)
    assert claim()[0] == identifier
    with transaction() as session:
        task = session.get(AgentTask, identifier)
        state = deepcopy(task.memory["planning"])
        evaluate(state, PAGE, ROWS, verified=True)
        task.memory = {**task.memory, "planning": state}
        job = session.get(Job, identifier)
        job.execution_state = {**job.execution_state, "worker_started": True}
        job.lease_until = time.time() - 1
    for expected in ("running", "queued", "cancelled"):
        data = client.get(f"/api/agent/tasks/{identifier}").json()
        assert data["status"] == expected
        assert data["execution"]["assessment"]["outcome"] != "verified"
        plan = data["planning"]
        assert_selection(plan, None, [])
        assert plan["plan"]["subtasks"][-1]["status"] != "completed"
        assert plan["plan"]["subtasks"][-1]["outcome"] != "Verified completion"
        if expected == "running":
            recover_expired()
        elif expected == "queued":
            client.post(f"/api/jobs/{identifier}/cancel").raise_for_status()
    with transaction() as session:
        assert session.get(AgentTask, identifier).memory["planning"] == state
