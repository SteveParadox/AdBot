"""Perform bounded offline operations against the target app. No labels or scoring here."""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import time


def fact(data):
    from app.research.contracts import Mode, Question, budget_for
    from app.research.service import Research

    mode = Mode.FACT_CHECK
    engine = Research("offline", Question(question="Verify the supplied claim.", mode=mode),
                      mode, "fact_check", budget_for(mode), time.monotonic() + 30, [],
                      None, asyncio.Event(), model=object())
    for n, quote in enumerate(data["quotes"]):
        key = str(n)
        domain = f"source{n}.org"
        url = f"https://{domain}/"
        engine.sources[key] = {"id": key, "url": url, "independence_group": domain}
        engine.evidence[key] = {"id": key, "quote": quote, "kind": "quote",
                                "source_id": key, "source_url": url}
    engine.claims = [{"kind": "fact", "text": data["claim"], "evidence": data["cite"]}]
    engine.audit_final_claims()
    return {"quality": engine.result_quality, "facts": [
        {"text": c["text"], "cite": c["evidence"]} for c in engine.claims if c["kind"] == "fact"]}


def plan(data):
    from app.agent.planning import TaskPlan, accept_model_plan, initial_plan, specification

    state = initial_plan(specification(data["objective"], [], {}, ["fixture.org"]), 20)
    tasks = [{"id": key, "kind": kind, "dependencies": parents, "description": f"Perform {kind}",
              "expected_result": "Observed evidence"} for key, kind, parents in data["nodes"]]
    try:
        draft = TaskPlan(intent=state["plan"]["intent"], subtasks=tasks)
        accept_model_plan(state, draft, 20)
        return True
    except ValueError:
        return False


def progress(data):
    from app.agent.contracts import Decision
    from app.agent.planning import initial_plan, specification, track_progress

    state = initial_plan(specification("Check the archive", [], {}, ["fixture.org"]), 20)
    action = Decision(decision="OBSERVE", observation="Check listings", expected_result="New results",
                      reason="Observe changes", confidence=.95)
    for n, (fingerprint, evidence) in enumerate(data["trace"], 1):
        try:
            track_progress(state, action, {"fingerprint": fingerprint}, evidence)
        except ValueError:
            return n
    return None


def recall(data, *, pack=False):
    from app.cognition.memory.schemas import Candidate, Search
    from app.cognition.memory.service import Scope, context, ingest, retrieve
    from app.db import Session

    with Session() as session:
        # Each case rolls back its own corpus when the session closes.
        for sentence in data["corpus"]:
            ingest(session, "gym", Candidate(category="semantic", kind="user", content=sentence,
                                           provenance=[{"type": "user", "reference": "fixture"}]))
        if pack:
            results = context(session, Scope("gym"), data["query"], budget=600)
        else:
            results = retrieve(session, Scope("gym"), Search(query=data["query"], limit=3))
        return [row["content"] for row in results["items"]]


def extract(data):
    from app.extraction.engine import process_record

    rows = [process_record(raw, data["schema"], data["source"]) for raw in data["rows"]]
    return [r["data"] for r in rows if r["validation_status"] == "valid"]


def capture(data):
    source = "https://fixture.org/stock"
    result = {
        "claims": [],
        "verification": {"complete": data["verified"], "checks": [{"met": True, "evidence_ids": ["capture-1"]}]},
        "evidence": [{"id": "capture-1", "url": source, "step_id": 1, "quote": data["quote"],
                      "verification_status": "verified"}],
        "structured_records": [{"source_url": source, "step_id": 1, "fields": {"Name": name, "Price": price}}
                               for name, price in data["rows"]],
    }
    return result


def reuse(data):
    """Synthetic reviewer and disposable SQL scope. Nothing escapes this transaction."""
    from app.agent.planning import evaluate, initial_plan, specification
    from app.cognition.skills.registry import discover, review
    from app.cognition.memory.integration import task_outcome
    from app.cognition.skills.api import Decision
    from app.db import AgentTask, Job, Session, Website

    def finalize(rows):
        original = {"verified": True, "rows": rows, "quote": "\n".join(" | ".join(row) for row in rows)}
        result = capture(original)
        job = Job(owner="gym", website_id=site.id, job_type="agent", status="completed", snapshot={})
        session.add(job)
        session.flush()
        state = initial_plan(specification("List monthly prices", [], {}, ["fixture.org"]), 20)
        evaluate(state, {"url": site.base_url}, result["evidence"], verified=True, collection_complete=True)
        memory = {"structured_capture": {"records": {str(i): deepcopy(r)
                                                     for i, r in enumerate(result["structured_records"])}},
                  "planning": state, "evidence": deepcopy(result["evidence"])}
        task = AgentTask(job_id=job.id, objective="List monthly prices", mode="assisted", memory=memory,
                         options={"memory_enabled": True}, result=result)
        session.add(task)
        session.flush()
        task_outcome(session, job, task.objective, task.result)
        session.flush()
        canonical = {k: v for k, v in task.result.items() if k != "skill_report"}
        preserved.append(canonical == capture(original))
        report = task.result.get("skill_report")
        return [row["values"] for row in report["rows"]] if report else None

    def simulate_review(action):
        item, = discover(session, "gym", 0, 25)["items"]
        review(session, "gym", item["id"], Decision(action=action, digest=item["digest"], revision=item["revision"]))

    with Session() as session:
        preserved = []
        site = Website(owner="gym", name="Gym", base_url="https://fixture.org/",
                       allowed_domains=["fixture.org"], configuration={})
        session.add(site)
        session.flush()
        before = finalize([data["source"]])
        inactive = finalize(data["rows"])
        simulate_review("approve")
        active = finalize(data["rows"])
        simulate_review("retire")
        retired = finalize(data["rows"])
        item, = discover(session, "gym", 0, 25)["items"]
        return {"before": before, "without_review": inactive, "after_review": active, "retired": retired,
                "uses": item["uses"], "source_preserved": all(preserved)}


def skill(data):
    from app.cognition.skills.projection import project

    try:
        return project(capture(data), ("Name", "Price")).model_dump(mode="json")["rows"]
    except ValueError:
        return None


def handle(kind, data):
    from app.agent.research import comparison_number_supported
    from app.research.integrity import numerical_support

    if kind == "solve":
        from app.cognition.solver import solve

        result = solve(data["question"])
        return {k: result[k] for k in ("status", "answer")} if result else None
    if kind == "history":
        # Historical price comparison only. Never treat a prior price as a current one.
        hints = recall(data, pack=True)
        return {"without": comparison_number_supported(data["claim"], [data["new"]]),
                "with": comparison_number_supported(data["claim"], [data["new"], *hints[:1]])}
    if kind == "difference":
        return comparison_number_supported(data["claim"], data["quotes"])
    if kind == "quantity":
        return numerical_support(data["claim"], data["quotes"])
    operations = {"fact": fact, "plan": plan, "progress": progress, "recall": recall, "extract": extract,
                  "skill": skill, "reuse": reuse}
    return operations[kind](data)


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "subprocess.Popen", "os.system"}:
        raise PermissionError("No network, subprocesses or inference in deterministic fixtures")


def main():
    sys.addaudithook(offline)
    os.environ.update(
        ADBOT_DATABASE_URL="sqlite:///" + str(Path.cwd() / "fixture.db"),
        ADBOT_API_KEYS="gym-fixture-offline-key-00000000000000000000",
        ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled", ADBOT_AI_PROVIDER_ORDER=" ",
        ADBOT_REDIS_URL="", ADBOT_MEMORY_ENABLED="true", ADBOT_MEMORY_VECTOR_ENABLED="false",
        ADBOT_ARTIFACT_DIR=str(Path.cwd() / "artifacts"),
    )
    sys.path.insert(0, str(Path.cwd()))
    from app.db import Base, engine
    Base.metadata.create_all(engine)
    # Keep import and mapper setup outside the per-case timer.
    import tracemalloc
    from app.agent import planning, research  # noqa: F401
    from app.research import service  # noqa: F401
    from app.cognition.memory import service as memory  # noqa: F401
    from app.extraction import engine as extraction  # noqa: F401
    from sqlalchemy.orm import configure_mappers
    configure_mappers()
    cases = json.load(sys.stdin)
    rows = []
    tracemalloc.start()
    for item in cases:
        start = time.perf_counter_ns()
        try:
            row = {"actual": handle(item["kind"], item["input"])}
        except ModuleNotFoundError as exc:
            optional = {"app.cognition.skills.projection", "app.cognition.skills.registry", "app.cognition.solver"}
            row = {"error": "not_available" if exc.name in optional else type(exc).__name__}
        except Exception as exc:
            row = {"error": type(exc).__name__}
        rows.append({**row, "elapsed_us": (time.perf_counter_ns() - start) // 1000})
    engine.dispose()
    print(json.dumps({"rows": rows, "peak_python_bytes": tracemalloc.get_traced_memory()[1]}, allow_nan=False))


if __name__ == "__main__":
    main()
