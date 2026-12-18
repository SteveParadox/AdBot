"""Focused additional review-protocol checks. Same isolated lab as replay.py."""
import argparse
import asyncio
import contextlib
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

import replay as lab


async def attempt(inputs):
    try:
        return {"result": await lab.checked(inputs)}
    except (ValueError, InterruptedError, asyncio.CancelledError, TimeoutError) as exc:
        return {"error": type(exc).__name__}


def raw_state(runner):
    with lab.transaction() as s:
        return s.get(lab.Job, runner.id).execution_state


async def protocol():
    from app.agent.api import task_output
    from app.agent.claim_review import Finding
    checks = {}
    args = lab.prepared(lab.CASES[0], steps=1)
    runner, _, _, evidence = args
    first, second = await attempt(args), await attempt(args)
    used = lab.state(runner.id)
    reused = runner.memory["claim_review"].get("reused", [])
    with lab.transaction() as s:
        job = s.get(lab.Job, runner.id)
        task = s.get(lab.AgentTask, runner.id)
        response = task_output(job, task)
        exposed = "review_ledger" in json.dumps(response)
        serialized = json.dumps(job.execution_state)
        leaked_text = any(t in serialized for t in (runner.token, runner.memory_owner, runner.objective, runner.memory_namespace, "Marigold", "example.invalid"))
    checks["ledger_minimization"] = {"raw_identifiers_or_text": leaked_text, "api_ledger": exposed,
                                     "passed": not (leaked_text or exposed)}
    evidence["2"]["url"] += "/new"
    changed = await attempt(args)
    checks["ceiling"] = {"initial": first, "repeat": second, "usage": used, "reused": reused, "changed": changed,
                         "passed": first == second == {"result": []} and used["units"] == 2
                         and reused == ["analyst", "critic"] and changed == {"error": "ValueError"}}
    lab.close_fixture(runner.id)
    args = lab.prepared(lab.CASES[1], steps=1)
    response = await attempt(args)
    used = lab.state(args[0].id)
    checks["three_or_none"] = {"outcome": response, "usage": used,
                               "passed": response == {"error": "ValueError"} and used["units"] == 0}
    lab.close_fixture(args[0].id)

    for probe in ("foreign_worker", "wrong_role", "missing_reference", "boolean_index", "budget_type",
                  "changed_source", "elapsed_deadline", "ledger_tamper"):
        args = lab.prepared(lab.CASES[0])
        runner = args[0]
        if probe == "foreign_worker":
            runner.memory_owner = "other"
        if probe == "elapsed_deadline":
            runner.deadline = time.time() + .12
            runner.gate.clear()
        if probe == "budget_type":
            with lab.transaction() as s:
                task = s.get(lab.AgentTask, runner.id)
                task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "max_steps": True}}
        if probe == "ledger_tamper":
            await lab.checked(args)
            with lab.transaction() as s:
                job = s.get(lab.Job, runner.id)
                malformed = copy.deepcopy(job.execution_state)
                if malformed.get("review_ledger"):
                    entry = next(iter(malformed["review_ledger"]["done"].values()))
                    entry["critic"] = [[0]]
                else:
                    malformed["review_ledger"] = {"version": 2, "done": {}}
                job.execution_state = malformed
        original = lab.review.analyze
        def pretend(*payload):
            if probe == "wrong_role":
                return [Finding("critic", 1, "conflicting_observation", ("1",))]
            if probe == "missing_reference":
                return [Finding("analyst", 1, "unsupported_detail", ("unknown-reference",))]
            if probe == "boolean_index":
                return [Finding("analyst", True, "unsupported_detail", ("1",))]
            if probe == "changed_source":
                runner.memory["evidence"][1]["step_id"] = 200
            return original(*payload)
        with patch.object(lab.review, "analyze", pretend):
            response = await attempt(args)
        usage = lab.state(runner.id)
        expected = "TimeoutError" if probe == "elapsed_deadline" else "ValueError"
        expected_units = 0 if probe in {"foreign_worker", "budget_type", "elapsed_deadline"} else 2
        checks[probe] = {"response": response, **usage, "passed": response == {"error": expected}
                          and not usage["active"] and usage["units"] == expected_units}
        lab.close_fixture(runner.id)
    return checks


async def run():
    async with lab.IOExecutor(2) as pool:
        token = lab.active_io.set(pool)
        try:
            with lab.mode(True):
                return await protocol()
        finally:
            lab.active_io.reset(token)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tree", type=Path)
    cli.add_argument("--database", choices=["sqlite", "postgres"], default="sqlite")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    tree = args.tree.resolve()
    result = {"checkout": tree.name, "database": args.database,
              "harness": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "lab": hashlib.sha256(Path(lab.__file__).read_bytes()).hexdigest()}
    with tempfile.TemporaryDirectory(prefix="review-protocol-") as temp:
        tmp = Path(temp)
        (tmp/"run").mkdir()
        with contextlib.chdir(tmp/"run"), lab.database_url(args.database, tmp) as url:
            result["schema"] = lab.bootstrap(tree, tmp, url)
            try:
                result["probes"] = asyncio.run(run())
            finally:
                lab.engine.dispose()
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps([name for name, row in result["probes"].items() if not row["passed"]]))
