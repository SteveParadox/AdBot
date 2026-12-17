"""Thin request adapters. No answer keys, grader imports, host paths or external calls."""

from __future__ import annotations

import asyncio
import time
from collections import Counter

from app.agent import model, model_contract, planning
from app.agent.budgeting import adaptive_budget, model_call_available
from app.agent.claim_review import Assertion, analyze, challenge
from app.agent.routing import ExecutionRoute, directory_intent, select_route
from app.cognition.memory import service
from app.cognition.memory.schemas import Candidate, Search
from app.cognition.solver import solve
from app.cognition.strategy import decide_strategy
from app.db import Session
from app.extraction.engine import process_record
from app.research.contracts import Mode, Question, budget_for
from app.research.integrity import numerical_support
from app.research.navigation import safe_link
from app.research.policy import PublicPolicy
from app.research.ranking import Independence, supporting_groups
from app.research.service import Research
from app.security import Policy, PolicyError


class Unavailable(Exception):
    """The checked-out application has no corresponding capability."""


def plan(p):
    state = planning.initial_plan(planning.specification(p["objective"], [], {}, ["fixture.org"]), 20)
    nodes = [
        dict(
            id=key,
            kind=kind,
            dependencies=deps,
            description=f"Perform {kind}",
            parent_id=p.get("parents", {}).get(key),
            expected_result="Observed evidence",
            step_budget=p.get("steps", 20),
            status="completed" if p.get("completed") == key else "pending",
        )
        for key, kind, deps in p["nodes"]
    ]
    intent = state["plan"]["intent"].copy()
    if "replaced" in p:
        intent.update(primary_objective=p["replaced"])
    if p.get("discard_constraints"):
        intent.update(constraints=[])
    try:
        draft = planning.TaskPlan(intent=intent, subtasks=nodes)
        planning.accept_model_plan(state, draft, 20)
        return True
    except ValueError:
        return False


def strategy(p):
    goal = p["objective"]
    state = planning.initial_plan(planning.specification(goal, [goal], {}, ["fixture.org"]), 15)
    state["route"] = p.get("route", select_route(goal, {}).name)
    memory = {
        "planning": state,
        "evidence": [{} for _ in range(p.get("items", 0))],
        "evidence_progress": {"stagnant_actions": p.get("stalled", 0)},
        "verification_feedback": p.get("rejected", False),
        "recover_with_navigation": p.get("navigation", False),
    }
    observation = {
        "elements": [{"actionable": True} for _ in range(p.get("controls", 0))],
        "http_status": p.get("status", 200),
    }
    return decide_strategy(
        memory,
        observation,
        research=p.get("research", True),
        step=p.get("step", 1),
        maximum=15,
        history_items=p.get("history", 0),
    ).method


def budget(p):
    options = dict(max_tokens=9000, max_steps=12, mode="assisted")
    try:
        envelope = adaptive_budget(
            "Collect an inventory",
            ExecutionRoute("general", ""),
            options,
            started_at=1000,
            duration=120,
            previous=p["previous"],
        )
    except ValueError:
        return None
    return dict(
        tokens=envelope["max_tokens"],
        steps=envelope["max_steps"],
        calls=envelope["max_model_calls"],
        deadline=envelope["deadline"],
        admitted=model_call_available(envelope, p["admitted"], p["purpose"]),
    )


def membership(items):
    try:
        from app.agent.membership import evaluate
    except ModuleNotFoundError as exc:
        if exc.name != "app.agent.membership":
            raise
    else:
        return evaluate(items)
    # Historic releases had only a row predicate, no comparable literal-operation endpoint.
    from app.agent.directory import _classify

    result = []
    for item in items:
        if item["operation"] != "semantic":
            raise Unavailable
        row = dict(
            name=item["name"],
            category=item.get("label", ""),
            topics=item.get("tags", []),
            description=item["description"],
        )
        row["quote"] = "\n".join([row["name"], row["category"], *row["topics"], row["description"]])
        entity = directory_intent(item["objective"], {}) or "semantic:" + item["subject"]
        verdict, excerpt = _classify(entity, row)
        result.append(
            {
                "prediction": "nonmatch" if verdict == "excluded" else verdict,
                "evidence": excerpt,
                "method": "legacy_row_predicate",
            }
        )
    return result


def sources(p):
    groups = Independence()
    documents, evidence = {}, {}
    for n, source in enumerate(p["sources"]):
        key = str(n)
        doc = dict(id=key, url=PublicPolicy().check(source["url"]), metadata=source["metadata"])
        documents[key] = doc
        groups.add(doc, [source["quote"]])
        evidence[key] = dict(id=key, quote=source["quote"], kind=source["kind"], source_id=key, source_url=doc["url"])
    groups.apply(documents)
    return documents, evidence


def fact(p):
    mode = Mode.FACT_CHECK
    engine = Research(
        "offline",
        Question(question="Verify the supplied claim.", mode=mode),
        mode,
        "fact_check",
        budget_for(mode),
        time.monotonic() + 30,
        [],
        None,
        asyncio.Event(),
        model=object(),
    )
    docs, evidence = sources(p)
    engine.sources.update(docs)
    engine.evidence.update(evidence)
    engine.claims = [{"kind": "fact", "text": p["claim"], "evidence": p["cite"]}]
    engine.audit_final_claims()
    return {
        "quality": engine.result_quality,
        "facts": [{"text": c["text"], "cite": c["evidence"]} for c in engine.claims if c["kind"] == "fact"],
    }


async def review(items, mode):
    """Replay the production specialist functions with the same observations in each arm."""
    assertions, excerpts, observations = [], {}, []
    for i, p in enumerate(items, 1):
        refs = tuple(f"{i}-{key}" for key in p["cite"])
        assertions.append(Assertion(i, p["claim"], refs))
        for j, quote in enumerate(p["quotes"]):
            key = f"{i}-{j}"
            observations.append((key, quote))
            if key in refs:
                excerpts[key] = quote
    statements = tuple((a.number, a.text) for a in assertions)
    arguments = (tuple(assertions), excerpts, ())
    others = (statements, tuple(observations))
    if mode == "parallel":
        analyst, critic = await asyncio.gather(
            asyncio.to_thread(analyze, *arguments), asyncio.to_thread(challenge, *others)
        )
    else:
        analyst = analyze(*arguments)
        critic = [] if mode == "analyst" else challenge(*others)
    vetoes = {issue.claim for issue in [*analyst, *critic]}
    return [a.number not in vetoes for a in assertions]


def remember(session, raw, *, historical=False):
    item = dict(category="semantic", kind="user", provenance=[dict(type="user", reference="fixture")])
    if historical:
        item["valid_from"] = 0
    item.update(raw)
    owner = item.pop("owner", "gym")
    return service.ingest(session, owner, Candidate(**item))


def recall(p, mode):
    with Session() as session:
        corpus = p["corpus"]
        texts = [row["content"] for row in corpus]
        scope = service.Scope("gym", agent_id=p.get("agent", ""))
        records = [remember(session, row, historical="at" in p) for row in corpus]
        if "forget" in p:
            service.forget(session, scope, [records[i].id for i in p["forget"]])
            if p.get("retry"):
                for i in p["forget"]:
                    remember(session, corpus[i])
        if mode == "cold":
            # The same query against a separate, empty workspace. No fabricated answers.
            scope = service.Scope("empty", agent_id=p.get("agent", ""))
        request = Search(query=p["query"], limit=3, at=p.get("at"), category=p.get("category"), agent_id=scope.agent_id)
        response = service.retrieve(session, scope, request)
        return [texts.index(row["content"]) if row["content"] in texts else -1 for row in response["items"]]


def usage(p):
    counts = Counter()
    try:
        model_contract.record_usage(
            p["usage"] if p["native"] else {"usage": p["usage"]},
            counts,
            native=p["native"],
            estimated_input=40,
            estimated_output=12,
        )
    except model_contract.ModelError:
        return None
    return [
        counts[key]
        for key in (
            "reported_input",
            "reported_output",
            "estimated_input",
            "estimated_output",
            "cached_tokens",
            "reasoning_tokens",
        )
    ]


def envelope(p):
    try:
        data = model_contract.parse_envelope(p["raw"])
        text = model_contract.completion_text(data, native=p["native"])
    except model_contract.ModelRefusal:
        return "refused"
    except (ValueError, TypeError, model_contract.ModelError):
        return "rejected"
    return "truncated" if text is None else "accepted"


def normalize(rows, schema, url):
    captured = [process_record(row, schema, url) for row in rows]
    return [row["data"] for row in captured if row["validation_status"] == "valid"]


ERRORS = {
    cls.__name__: cls
    for cls in (
        ValueError,
        RuntimeError,
        ConnectionError,
        TimeoutError,
        PermissionError,
        PolicyError,
        model.ModelError,
        model.ModelQuotaExceeded,
    )
}


async def run(task, p, mode):
    match task:
        case "solve":
            answer = solve(p["question"])
            if answer is None:
                return "abstain"
            return answer["answer"] if answer["status"] == "computed" else answer["status"]
        case "route":
            return select_route(p["objective"], p["options"]).name
        case "contract":
            spec = planning.specification(p["objective"], p["criteria"], p["options"], ["fixture.org"])
            return [
                spec["permissions"]["form_input"],
                spec["permissions"]["downloads"],
                any(a["category"] == "clarify" for a in spec["ambiguities"]),
            ]
        case "failure":
            return planning.classify_failure(ERRORS[p["error"]](p["message"]))
        case "origins":
            docs, evidence = sources(p)
            return len(supporting_groups(list(evidence), evidence, docs))
        case "policy":
            try:
                Policy(p["domains"], p["config"]).check(p["url"])
                return True
            except PolicyError:
                return False
        case "link":
            return safe_link(**p) is not None
        case "numbers":
            return numerical_support(p["claim"], p["quotes"])
        case "admission":
            with Session() as session:
                try:
                    return remember(session, p) is not None
                except ValueError:
                    return False
        case "assess":
            from app.agent.outcomes import assess

            result = assess(p)
            return {"outcome": result["outcome"], "verified_count": result["verified_count"]}
        case "recommend":
            from app.agent.adaptation import recommend

            return recommend(p)["strategy"]
        case "extract":
            return normalize(p["rows"], p["schema"], p["source"])
        case "membership" | "matrix":
            results = membership([p] if task == "membership" else p["items"])
            return [
                {"prediction": row["prediction"], "evidence": row.get("evidence"), "method": row.get("method")}
                for row in results
            ]
        case "recall":
            return recall(p, mode)
        case "review" | "portfolio":
            results = await review([p] if task == "review" else p["assertions"], mode)
            return results[0] if task == "review" else results
        case _:
            methods = {
                "plan": plan,
                "strategy": strategy,
                "budget": budget,
                "fact": fact,
                "usage": usage,
                "envelope": envelope,
            }
            return methods[task](p)
