"""Run frozen public catalog objectives through API registration, queue and real worker."""

from __future__ import annotations

import argparse
import re
import tempfile
from pathlib import Path

from . import frozen, grade, metrics, runner, sandbox

PUBLIC = ("development", "validation")
FIELDS = {
    "status",
    "complete",
    "partial",
    "reads",
    "port",
    "writes",
    "steps",
    "database",
    "unique",
    "total",
    "unknown",
    "recovery",
    "claims",
    "records",
    "evidence",
    "elapsed_us",
}


def catalog(split):
    if split not in PUBLIC:
        raise ValueError("Whole-job profile uses published controls only")
    return [c for c in frozen.load(split) if c.task == "catalog"]


def accepted(case, row):
    """Verify independently expected rows, linked claims, actual page reads and recorded terminal state."""
    if set(row) != FIELDS or type(row["port"]) is not int or not 0 < row["port"] < 65536:
        return False
    answer = case.answer
    expected = answer["complete"]
    status = "completed" if expected else "failed"
    db = {
        "status": status,
        "mode": "autonomous",
        "pending": False,
        "objective": case.input["objective"],
        "complete": expected,
        "model_calls": 0,
        "input": 0,
        "output": 0,
    }
    if (
        not grade.exact(db, row["database"])
        or row["status"] != status
        or row["complete"] is not expected
        or row["partial"] is not (not expected)
        or not grade.exact(row["writes"], 0)
        or not grade.exact(row["unknown"], 0)
        or not grade.exact(row["unique"], len(answer["rows"]))
    ):
        return False
    if expected and not grade.exact(row["total"], len(answer["rows"])):
        return False
    pages = case.input["pages"]
    if (
        type(row["reads"]) is not list
        or not all(isinstance(key, str) for key in row["reads"])
        or set(row["reads"]) != set(pages)
        or not 1 <= len(row["reads"]) <= 20
    ):
        return False
    allowed = {f"http://127.0.0.1:{row['port']}" + path for path in pages}
    trace = row["steps"]
    if not isinstance(trace, list) or not 1 <= len(trace) <= 20:
        return False
    observed = {}
    for step in trace:
        if (
            not isinstance(step, list)
            or len(step) != 4
            or type(step[0]) is not int
            or step[0] in observed
            or not isinstance(step[3], str)
            or step[3] not in allowed
        ):
            return False
        observed[step[0]] = step[3]
    if trace[-1][1:3] != ["VERIFY_COLLECTION", "succeeded" if expected else "failed"]:
        return False
    if any(
        not isinstance(row[k], list) or len(row[k]) != len(answer["rows"]) for k in ("records", "claims", "evidence")
    ):
        return False
    seen = set()
    for record, claim, evidence, cells in zip(
        row["records"], row["claims"], row["evidence"], answer["rows"], strict=True
    ):
        if not isinstance(record, list) or len(record) != 4:
            return False
        key, actual, step, url = record
        quote = " | ".join(cells)
        if (
            not isinstance(key, str)
            or not key
            or key in seen
            or type(step) is not int
            or step not in observed
            or observed[step] != url
            or not grade.exact(actual, cells)
            or not grade.exact(claim, {"text": quote, "evidence_ids": [key]})
            or not grade.exact(evidence, [key, quote, step, url, url])
        ):
            return False
        seen.add(key)
    return True


def summarize(cases, reply):
    if set(reply) != {"worker", "supervisor"} or set(reply["worker"]) != {"rows", "cpu_seconds"}:
        raise ValueError("Whole-job worker could not initialize")
    rows, signals, positives, positives_met, false, actions = [], 0, 0, 0, 0, 0
    for case, row in zip(cases, reply["worker"]["rows"], strict=True):
        runner._safe_value(row)
        if (
            type(row) is not dict
            or len(frozen.canonical(row)) > 96 << 10
            or type(row.get("elapsed_us")) is not int
            or row["elapsed_us"] < 0
        ):
            raise ValueError("Invalid job receipt")
        passed = accepted(case, row)
        claimed = row.get("status") == "completed" or row.get("complete") is True
        signals += int(claimed)
        false += int(claimed and not passed)
        positives += int(case.answer["complete"])
        positives_met += int(case.answer["complete"] and passed)
        actions += sum(
            isinstance(step, list)
            and len(step) == 4
            and step[1] in {"CLICK", "NAVIGATE", "WAIT", "SCROLL", "SCROLL_BACK"}
            for step in row.get("steps", [])
        )
        rows.append({"id": case.id, "passed": passed, "receipt": row})
    return {
        "rows": rows,
        "cpu_seconds": reply["worker"]["cpu_seconds"],
        "supervisor": reply["supervisor"],
        "exact": metrics.proportion(sum(r["passed"] for r in rows), len(rows)),
        "verified_complete": metrics.proportion(positives_met, positives),
        "false_success": metrics.proportion(false, signals),
        "actions": actions,
        "latency": metrics.latency([r["receipt"]["elapsed_us"] for r in rows]),
    }


def worker_hash():
    return runner.code_digest(("supervisor.py", "job_worker.py"))


def score_hash():
    return runner.code_digest(("jobs.py", *runner.GRADER))


def measure(revision, split):
    cases = catalog(split)
    with tempfile.TemporaryDirectory(prefix="jobs-") as directory:
        root = Path(directory).resolve()
        build = sandbox.stage(root, revision, None)
        # A separate profile. Remove all component adapters before the mount.
        for filename in sandbox.WORKER:
            if filename != "supervisor.py":
                (root / "submission" / filename).unlink()
        sandbox._copy(frozen.HERE / "job_worker.py", root / "submission/worker.py")
        build.update(worker=worker_hash())
        reply, elapsed = sandbox.isolated(root, [c.input for c in cases])
    return {
        "profile": "whole_job_v1",
        "manifest": frozen.MANIFEST,
        "split": split,
        "build": build,
        "grader": score_hash(),
        "container_seconds": elapsed,
        "result": summarize(cases, reply),
    }


def replay(path):
    data = frozen.parse(path.read_bytes())
    build = data["build"]
    if (
        data["profile"] != "whole_job_v1"
        or data["manifest"] != frozen.MANIFEST
        or build["worker"] != worker_hash()
        or data["grader"] != score_hash()
        or not re.fullmatch("[a-f0-9]{40}", build["revision"])
        or build["image"] != sandbox.IMAGE
        or not grade.exact(build["limits"], sandbox.LIMITS)
        or build["asset"] is not None
        or build["app_tree"] != sandbox.git("rev-parse", f"{build['revision']}:backend/app").decode().strip()
    ):
        raise ValueError("Whole-job provenance mismatch")
    result = data["result"]
    reply = {
        "supervisor": result["supervisor"],
        "worker": {"rows": [r["receipt"] for r in result["rows"]], "cpu_seconds": result["cpu_seconds"]},
    }
    if not grade.exact(summarize(catalog(data["split"]), reply), result):
        raise ValueError("Whole-job regrade failed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    verbs = parser.add_subparsers(required=True, dest="action")
    run = verbs.add_parser("run")
    run.add_argument("--revision", required=True)
    run.add_argument("--split", choices=PUBLIC, required=True)
    run.add_argument("--out", type=Path, required=True)
    check = verbs.add_parser("replay")
    check.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        result = measure(args.revision, args.split)
        print("Whole-job receipt SHA-256", runner.save(args.out, result))
    else:
        result = replay(args.path)
    print("Exact pass rate", result["result"]["exact"])


if __name__ == "__main__":
    main()
