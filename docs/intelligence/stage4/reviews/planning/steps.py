"""Synthetic research steps and JSON checkpoint replay. No browser, SQL, model or worker."""

import asyncio
import json
from copy import deepcopy
from dataclasses import asdict
from unittest.mock import patch
from common import Namespace, plan, planning, routing
from app.agent.runner import AgentRunner
from app.agent.progress import record_evidence_progress
from app.cognition.strategy import decide_strategy, remember_strategy
from completion import decision, Policy

objective = "Find the parking policy and enrollment deadline."
criteria = ("Parking policy", "Enrollment deadline")
parking = "Parking policy permits registered students to park west of the building."
deadline = "The enrollment deadline is July 19."
url = "https://example.test/catalog"
maximum = 25


def page(i, passage=None):
    return dict(
        url=f"{url}/{i}",
        title="Catalog",
        headings=["Catalog"],
        fingerprint=str(i),
        http_status=200,
        research_chunks=[dict(quote=passage, heading="Catalog", entities=[])] if passage else [],
        elements=[
            dict(element_id=1, name="View next", role="link", actionable=True, href=f"{url}/{i + 1}")
        ],
    )


async def inline(func, *args, **kwargs):
    if func.__name__ == "persist":
        return
    if func.__name__ != "dataset_count":
        raise AssertionError("Unexpected DB call")
    return 0


def setup(memory=None, proposal=None):
    r = AgentRunner.__new__(AgentRunner)
    r.options, state = plan(objective, criteria, maximum)
    route = routing.select_route(objective, r.options)
    assert route.name == "research"
    r.objective = objective
    r.memory = (
        memory
        if memory is not None
        else {"evidence": [], "visited_urls": [], "execution_route": asdict(route)}
    )
    r.snapshot = {"allowed_domains": ["example.test"]}
    r.title_lookup_mode = False
    r.research_mode = True
    r.policy = Policy(["example.test"])
    r.controller = Namespace()

    async def optimistic(kind, payload, schema, **kwargs):
        if kind != "plan" or not proposal:
            raise AssertionError("Unexpected provider simulation")
        draft = deepcopy(payload["seed_plan"])
        proposal(draft)
        return schema.model_validate(draft)

    r.ask_model = optimistic
    return r


async def strategies(which):
    r = setup()
    first = page(1, parking)
    await r.prepare_plan(first, deterministic=True)
    await r.save_research_observation(first, 1, r.controller, persist=False)
    rows = []
    state = r.memory["planning"]
    actual = first
    for i in range(1, maximum + 1):
        if i > 1:
            await r.prepare_plan(actual, deterministic=True)
        mem = r.memory
        choice = decide_strategy(mem, actual, research=True, step=i, maximum=maximum, history_items=0)
        remember_strategy(state, choice)
        high = state.get("observed_progress", {})
        info = dict(
            step=i,
            method=choice.method,
            uncovered=choice.uncovered,
            observations=choice.observation_count,
            stale=choice.stagnant,
            suggested=state.get("adaptation", {}).get("strategy"),
            coverage_stalls=high.get("coverage_stalls"),
            gains=high.get("gains"),
        )
        rows.append(info)
        if choice.method in {"stop", "finalize"}:
            break
        mem.pop("recover_with_navigation", None)
        planning.guard(state, decision("NAVIGATE", url=actual["elements"][0]["href"]), actual)
        if which == "archive":
            line = f"Parking policy archive number {i} was checked for pagination."
        elif which == "cloned":
            line = parking
        elif which == "cosmetic":
            line = parking + " " * i
        elif which == "irrelevant":
            line = f"Events page {i} was revised."
        elif which == "recovered":
            line = deadline if i == 8 else None
        else:
            raise AssertionError(which)
        before = len(mem["evidence"])
        actual = page(i + 1, line)
        await r.save_research_observation(actual, i, r.controller, persist=False)
        after = len(mem["evidence"])
        stagnant = record_evidence_progress(mem, before, after)
        if stagnant == 6:
            mem["recover_with_navigation"] = True
        if stagnant >= 10:
            info["runner_stop"] = "no_new_evidence"
            break
    return dict(panel="strategy", scenario=which, steps=len(rows), log=rows, portfolio=state.get("methods"))


def synopsis(state):
    return {
        n["id"]: dict(
            status=n["status"],
            actions=n.get("actions"),
            receipt=len(n["evidence_ids"]),
            criteria=n["criteria"],
        )
        for n in state["plan"]["subtasks"]
    }


async def resume(which):
    r = setup()
    initial = page(1, parking)
    second = page(2, deadline)
    await r.prepare_plan(initial, deterministic=True)
    await r.save_research_observation(initial, 1, r.controller, persist=False)
    await r.prepare_plan(initial, deterministic=True)
    s = r.memory["planning"]
    planning.guard(s, decision("NAVIGATE", url=second["url"]), initial)
    before = synopsis(s)
    if which in {"after_timeout", "low_level_recovery"}:
        planning.replan(s, TimeoutError("Network timeout"), initial, action_only=which == "after_timeout")
    copy = json.loads(json.dumps(r.memory))
    target = copy["planning"]
    if which == "gone":
        copy["evidence"] = []
    elif which == "changed":
        copy["evidence"][0]["quote"] = "Parking policy is not available."
    elif which == "unrelated":
        copy["evidence"][0]["criteria_hints"].append(criteria[1])
    elif which == "premature":
        for node in target["plan"]["subtasks"]:
            node["status"] = "completed"
            node["evidence_ids"] = [copy["evidence"][0]["id"]]
    fresh = setup(copy)
    out = dict(panel="resume", scenario=which, before=before)
    try:
        await fresh.prepare_plan(initial, deterministic=True)
        out.update(
            restored=synopsis(target),
            open=target.get("restored_dependencies", []),
            working=target["active_subtask"],
            coverage=fresh.memory.get("research_coverage", {}).get("criteria"),
        )
        if which == "normal":
            await fresh.save_research_observation(second, 2, fresh.controller, persist=False)
            await fresh.prepare_plan(second, deterministic=True)
            out["continued"] = synopsis(target)
    except ValueError as exc:
        out["error"] = str(exc)[:200]
    return out


async def draft(which):
    def amend(p):
        root, collect, verify = p["subtasks"]
        if which == "all":
            return
        if which == "empty":
            collect["criteria"] = []
            verify["criteria"] = []
        elif which == "omit":
            collect["criteria"] = collect["criteria"][:1]
            verify["criteria"] = verify["criteria"][:1]
        elif which == "invent":
            verify["criteria"] = ["Any supported facts suffice."]
        elif which == "extra":
            p["intent"]["constraints"].append("Only use the parking policy.")
        elif which == "status":
            collect["status"] = "completed"
        elif which == "loop":
            root["dependencies"] = [verify["id"]]
        elif which == "objective":
            p["intent"]["primary_objective"] = "Find any parking information."
        elif which == "short":
            collect["step_budget"] = 1

    r = setup(proposal=amend)
    first = page(1, parking)
    await r.prepare_plan(first, deterministic=False)
    s = r.memory["planning"]
    await r.save_research_observation(first, 1, r.controller, persist=False)
    await r.prepare_plan(first, deterministic=True)
    out = dict(
        panel="draft",
        scenario=which,
        appears_accepted=not bool(s["warnings"]),
        warnings=s["warnings"],
        nodes=synopsis(s),
        working=s["active_subtask"],
        intent=s["plan"]["intent"]["constraints"],
        criteria=r.verification_criteria(),
    )
    if which == "short":
        planning.guard(s, decision("NAVIGATE", url=page(2)["url"]), first)
        await r.prepare_plan(page(2), deterministic=True)
        try:
            planning.guard(s, decision("NAVIGATE", url=page(3)["url"]), page(2))
        except ValueError as e:
            out["error"] = str(e)
    return out


async def main():
    with patch("app.agent.runner.database_call", inline):
        for scenario in ("archive", "cloned", "cosmetic", "irrelevant", "recovered"):
            print(json.dumps(await strategies(scenario)))
        for scenario in (
            "normal",
            "gone",
            "changed",
            "after_timeout",
            "low_level_recovery",
            "premature",
            "unrelated",
        ):
            print(json.dumps(await resume(scenario)))
        for scenario in ("all", "empty", "omit", "invent", "extra", "status", "loop", "objective", "short"):
            print(json.dumps(await draft(scenario)))


if __name__ == "__main__":
    asyncio.run(main())
