"""Worker-side capture. Copy to a disposable worktree's backend tests before use."""
from contextlib import nullcontext
from dataclasses import asdict
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent.contracts import Decision
from app.agent.runner import AgentRunner
from app.agent.routing import select_route
from app.config import settings
from app.db import AgentStep, AgentTask, transaction
from app.jobs import claim
from app.security import PolicyError
from test_agent import new_task
from review_selection_cases import ALTERNATIVE, CATALOG, DIALOG, LOOKUP, SITE, TRIALS


def link(key, name, href):
    return dict(role="link", actionable=True, visible=True, ordinary_link=True, name=name, href=href, element_id=key)


def page(trial):
    controls = trial.controls.split()
    field = dict(tag="input", type="search", role="searchbox", actionable=True, visible=True,
                 name="Search", element_id="input", ambiguous=trial.attempts == "ambiguous")
    elements = {
        "link": link("inventory", "River crossings inventory", CATALOG),
        "opener": link("disclose", "Site Search", DIALOG),
        "otheropener": link("another", "Search articles", SITE + "new"),
        "weak": link("secondary", "Crossings", ALTERNATIVE),
        "field": dict(field, form={"action": LOOKUP, "method": "GET", "search": True}),
        "post": dict(field, form={"action": LOOKUP, "method": "POST", "search": True}),
        "otherpost": dict(field, form={"action": LOOKUP + "/other", "method": "POST", "search": True}),
    }
    groups = [dict(id="g2", label="Observed", kind="table", observed_count=4)] if "group" in controls else []
    return dict(url=SITE, title="Crossing log", headings=[], text="",
                fingerprint="observed-map", screenshot_path=None, http_status=200,
                dialogs=[{"visible": True}] if "modal" in controls else [],
                record_groups=groups, elements=[elements[k] for k in controls if k in elements])


class Captured(Exception):
    pass


async def play(runner, trial):
    route = select_route(trial.objective, runner.options)
    runner.memory["execution_route"] = asdict(route)
    runner.research_mode = route.name in {"comparison", "informational", "research"}
    checks, options = [], []
    reviews = []

    async def navigate(url):
        assert url == SITE

    async def observe(**kwargs):
        return page(trial)

    async def permit(url):
        checks.append(url)
        if trial.disabled == "fresh" and url == DIALOG or trial.disabled == "link" and url == CATALOG:
            raise PolicyError("Robots disallow this source")
        if trial.disabled == "transient" and url == DIALOG and checks.count(url) == 1:
            raise PolicyError("robots.txt unavailable")
        return runner.policy.check(url)

    async def fixture(operation, data, schema, observation=None):
        options.append(operation)
        if operation == "plan":
            raise ValueError("Unneeded model plan")
        assert operation == "decide" and schema is Decision
        kw = {}
        if trial.model == "NAVIGATE":
            kw.update(url=CATALOG)
        elif trial.model == "CLICK":
            kw.update(target={"element_id": "inventory"}, input_method="keyboard")
        else:
            kw.update(text="Blocked")
        return Decision(decision=trial.model, confidence=.8, observation="Synthetic", reason="inspect",
                        expected_result="Identify crossings", **kw)

    async def review(step_id, decision, controller, observation):
        with transaction() as session:
            step = session.get(AgentStep, step_id)
            assert step.decision == decision.model_dump()
            assert step.job_id == runner.id
            assert step.observation["fingerprint"] == "observed-map"
        reviews.append(step_id)
        raise Captured(decision.decision + (" " + decision.url if decision.url else "") +
                       (" " + decision.target.element_id if decision.target else ""))

    controller = SimpleNamespace(navigate=navigate, engine=SimpleNamespace(phase=nullcontext),
                                 observer=SimpleNamespace(structural_groups={}, safe_text=str, sanitize=lambda x: x),
                                 observe=observe, tabs={}, active="t1")
    runner.permitted, runner.ask_model, runner.review = permit, fixture, review
    try:
        await runner.execute_routed_steps(controller, route, runner.research_mode)
    except Captured as done:
        result = done.args[0]
    except RuntimeError as error:
        if not any(x in str(error) for x in ("recovery budget", "bounded discovery", "step budget")):
            raise
        result = "BLOCK"
    else:
        raise AssertionError("Unexpected completion before review")
    with transaction() as session:
        steps = session.scalars(select(AgentStep).where(AgentStep.job_id == runner.id).order_by(AgentStep.number))
        trace = [{"proposed": (s.decision or {}).get("decision"), "status": s.status,
                  "category": (s.outcome or {}).get("failure_classification")} for s in steps]
        memory = session.get(AgentTask, runner.id).memory
        assert len(trace) <= runner.options["max_steps"]
        return {"route": route.name, "admitted": result, "attempts": memory.get("search_attempts", []),
                "openers": memory.get("search_openers", []), "policy_count": memory.get("policy_denial_attempts", 0),
                "permission": memory["planning"]["specification"]["permissions"].get("read_search"),
                "checks": checks, "fixture": options, "trace": trace, "review_count": len(reviews)}


@pytest.mark.parametrize("trial", TRIALS, ids=[t.label for t in TRIALS])
async def test_proposal(client, target, monkeypatch, trial):
    # No listeners, outside endpoints, browser, model, messages or dispatched actions.
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider", "local")
    monkeypatch.setattr(cfg, "ai_model", "mock-review")
    monkeypatch.setattr(cfg, "agent_max_retries", 3)
    approvals = [{"url": LOOKUP, "verified_read_only": True, "query_field": "q"}] if trial.approval else []
    criteria = [trial.criteria or trial.objective]
    task = new_task(client, target, trial.objective, mode="autonomous", max_steps=6, memory_enabled=False,
                    allow_search_input=trial.scope, approved_post_search=approvals, success_criteria=criteria)
    params = claim()
    runner = AgentRunner(*params)
    assert runner.id == task["id"]
    if trial.disabled in {"cached", "field"}:
        runner.memory["policy_restrictions"] = {DIALOG if trial.disabled == "cached" else LOOKUP: "robots_restriction"}
    if trial.attempts == "opener":
        runner.memory["search_openers"] = [[SITE, "link", "site search", DIALOG]]
    if trial.attempts == "full":
        runner.memory["search_attempts"] = [SITE + "past/" + str(i) for i in range(8)]
    if trial.attempts == "stuck":
        runner.memory["recent_actions"] = [{"action": "SCROLL", "outcome": {
            "after_url": SITE, "information_progress": False}}] * 2
    if trial.attempts == "reassessed":
        runner.memory["terminal_reassessment"] = True
    initial = await play(runner, trial)
    repeated = await play(AgentRunner(*params), trial) if trial.interrupt else None
    out = dict(label=trial.label, initial=initial, resume=repeated)
    dest = Path(os.environ["SELECTION_ARCHIVE"]) / f"{trial.label}.json"
    with dest.open("x") as f:
        print(json.dumps(out, sort_keys=True), file=f)
