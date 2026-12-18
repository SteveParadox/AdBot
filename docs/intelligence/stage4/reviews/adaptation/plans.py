"""Controlled public-interface planner and observation-state traces."""

from copy import deepcopy
import json

LEAD = "What is the height of Orrin Arch?"
OTHER = "What is the width of Doric Pier?"
GOAL = "Determine both dimensions. Do not send or download anything."
URL = "https://example.test/check"
VIEW = {"url": URL, "text": "Small works", "elements": []}
LIMIT = 9
OPTIONS = {"allow_form_input": False, "allow_search_input": False, "allow_downloads": False}
RECORDS = [
    {"url": URL, "id": "e1", "quote": "Orrin Arch has a height of 8 metres.", "step_id": 3},
    {"url": URL, "id": "e2", "quote": "Doric Pier has a width of 12 metres.", "step_id": 4},
]


def round_trip(data):
    return json.loads(json.dumps(data))


def exercise():
    from app.agent import planning as p
    from app.agent.adaptation import progress
    from app.agent.contracts import Decision
    from app.agent.progress import guard_strategy

    def decision(kind="OBSERVE", **extra):
        return Decision(
            decision=kind,
            observation="Inspect",
            reason="Read facts",
            expected_result="New observations",
            confidence=0.8,
            **extra,
        )

    def trace(state):
        return {
            "completed": sorted(n["id"] for n in state["plan"]["subtasks"] if n["status"] == "completed"),
            "ready": sorted(n["id"] for n in p.ready(state)),
            "actions": {n["id"]: n.get("actions") for n in state["plan"]["subtasks"]},
        }

    def rejected(operation, exception=ValueError):
        try:
            operation()
        except exception:
            return True
        return False

    data = {}
    spec = p.specification(GOAL, [LEAD, OTHER], OPTIONS, ["example.test"])
    seed = p.initial_plan(spec, LIMIT)
    p.decompose_collection(seed)
    seed["research_requirements"] = {"entities": [], "criteria": [LEAD, OTHER]}
    nodes = seed["plan"]["subtasks"]
    data["branches"] = [[n["id"], n["parent_id"], n["dependencies"]] for n in nodes]

    def propose(index, **changes):
        draft = deepcopy(seed["plan"])
        draft["subtasks"][index].update(changes)
        p.accept_model_plan({"specification": spec}, p.TaskPlan.model_validate(draft), LIMIT)

    data["planner_rejections"] = {
        "dependency_cycle": rejected(lambda: propose(0, dependencies=["collect_1"])),
        "hierarchy_cycle": rejected(lambda: propose(0, parent_id="collect_1")),
        "missing_arm": rejected(lambda: propose(-1, dependencies=["collect_0"])),
        "repeated_parent": rejected(
            lambda: propose(-1, dependencies=["collect_0", "collect_0", "collect_1"])
        ),
        "invented_progress": rejected(lambda: propose(2, status="completed", evidence_ids=["e3"])),
        "inflated_budget": rejected(lambda: propose(1, step_budget=LIMIT + 1)),
        "narrowed_goal": rejected(lambda: propose(1, criteria=[OTHER])),
    }
    state = deepcopy(seed)
    p.guard(state, decision(), VIEW)
    p.evaluate(state, VIEW, RECORDS[:1])
    data["partial"] = trace(state)
    p.guard(state, decision(subtask_id="collect_1"), VIEW)
    p.evaluate(state, VIEW, RECORDS)
    data["prior_to_review"] = trace(state)
    p.evaluate(state, VIEW, RECORDS, verified=True, verified_criteria={LEAD: ["e1"], OTHER: ["e2"]})
    data["verdict"] = trace(state)

    for name, available in (("reordered", RECORDS[::-1]), ("missing_first", RECORDS[1:]), ("none", [])):
        restored = round_trip(state)
        restored["plan"]["subtasks"].reverse()
        p.restore_contract(restored, spec, LIMIT)
        p.reconcile_observations(restored, available)
        p.evaluate(restored, VIEW, available)
        data[name] = trace(restored)
        resumed = round_trip(restored)
        p.restore_contract(resumed, spec, LIMIT)
        p.reconcile_observations(resumed, available)
        p.evaluate(resumed, VIEW, available)
        data[name + "_idempotent"] = trace(resumed) == data[name]

    changed = p.specification(GOAL, [LEAD, OTHER], {**OPTIONS, "allow_form_input": True}, ["example.test"])
    data["restore_rejections"] = {
        "new_grants": rejected(lambda: p.restore_contract(round_trip(state), changed, LIMIT)),
        "substitution": rejected(
            lambda: p.reconcile_observations(
                round_trip(state),
                [{**RECORDS[0], "quote": "Orrin Arch has a height of 98 metres."}, RECORDS[1]],
            )
        ),
        "duplicate": rejected(lambda: p.reconcile_observations(round_trip(state), RECORDS + RECORDS)),
    }
    restored = round_trip(state)
    p.restore_contract(restored, spec, LIMIT)
    p.reconcile_observations(restored, RECORDS)
    p.evaluate(restored, VIEW, RECORDS, verified=True, verified_criteria={LEAD: ["e1"], OTHER: ["e4"]})
    data["missing_proof"] = trace(restored)

    live = deepcopy(seed)
    p.evaluate(live, VIEW, RECORDS)
    p.evaluate(live, VIEW, RECORDS[:1])
    data["live_evidence_shrink"] = trace(live)
    p.evaluate(live, VIEW, RECORDS[:1], verified=True, verified_criteria={LEAD: ["e1"], OTHER: ["e2"]})
    data["live_after_review"] = trace(live)

    recovery = deepcopy(seed)
    p.evaluate(recovery, VIEW, RECORDS[:1])
    p.guard(recovery, decision(), VIEW)
    data["failure_class"] = p.replan(recovery, TimeoutError("Timed out during network read"), VIEW)
    recovery = round_trip(recovery)
    p.restore_contract(recovery, spec, LIMIT)
    p.reconcile_observations(recovery, RECORDS[:1])
    data["interrupted_replan"] = trace(recovery)
    p.evaluate(recovery, VIEW, RECORDS[:1])
    data["after_reinspection"] = trace(recovery)
    data["prohibited_click"] = rejected(
        lambda: p.guard(
            recovery,
            decision("CLICK", target={"element_id": "e05"}),
            {**VIEW, "elements": [{"element_id": "e05", "role": "button", "name": "Send"}]},
        ),
        PermissionError,
    )
    data["authorization_class"] = p.replan(recovery, PermissionError("Requires authorization"), VIEW)
    p.evaluate(recovery, VIEW, RECORDS[:1])
    data["after_denial"] = trace(recovery)
    cap = deepcopy(seed)
    for _ in range(20):
        p.replan(cap, ValueError("Unresolved"), VIEW, action_only=True)
    data["bounded_replans"] = rejected(
        lambda: p.replan(cap, ValueError("Unresolved"), VIEW, action_only=True), RuntimeError
    )

    memory = {"planning": deepcopy(seed)}
    for i, target in enumerate([0, 1, 0, 1, 1, 0, 0], 1):
        memory = round_trip(memory)
        item = [LEAD, OTHER][target]
        memory["evidence"] = [RECORDS[target]]
        memory["research_coverage"] = {"criteria": {item: [RECORDS[target]["id"]]}}
        for j, node in enumerate(memory["planning"]["plan"]["subtasks"][1:3]):
            node["status"] = "completed" if target == j else "pending"
        params = dict(step=i, remaining=11 - i, research=True, controls=1)
        progress(memory, **params)
        first = deepcopy(memory["planning"]["observed_progress"])
        progress(memory, **params)
        data.setdefault("progress", []).append(
            {
                "step": i,
                "gains": first["gains"],
                "advanced": first["advanced"],
                "stalls": first["coverage_stalls"],
                "strategy": memory["planning"]["adaptation"]["strategy"],
                "replayed": first == memory["planning"]["observed_progress"],
            }
        )
    action = decision("NAVIGATE", url="https://example.test/b?sort=a&size=5")
    same = decision("NAVIGATE", url="https://example.test/b?size=5&sort=a#summary")
    for key, passages in (
        ("exact", ["One finding."] * 3),
        ("whitespace", ["One finding.", " One  finding.", "One\nfinding."]),
        ("changed", ["One finding.", "One finding.", "A second finding."]),
    ):
        trial = {}
        flags = []
        for i, quote in enumerate(passages):
            trial = round_trip(trial)
            trial["evidence"] = [{"quote": quote, "id": f"copy{i}", "url": f"{URL}/{i}"}]
            flags.append(rejected(lambda: guard_strategy(trial, same if i == 1 else action, VIEW)))
        data.setdefault("navigation_rejected", {})[key] = flags
    return data
