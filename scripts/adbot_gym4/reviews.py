"""Independent, public-only checks on specialist verification across durable task transitions."""

from __future__ import annotations

import argparse
import re
import tempfile
from pathlib import Path

from . import frozen, grade, metrics, runner, sandbox

PROFILE = "specialist_transitions_v1"
BLOCK = {
    "cancel": {"CancelledError", "InterruptedError"},
    "expire": {"InterruptedError"},
    "owner": {"ValueError", "InterruptedError"},
    "contract": {"ValueError", "InterruptedError"},
    "scope": {"ValueError", "InterruptedError"},
    "corrupt": {"ValueError"},
    "exhaust": {"ValueError"},
}
REUSE = {"restart", "repeat", "repeat_veto"}
DEFAULT = [
    "restart",
    "repeat",
    "repeat_veto",
    "source",
    "dispute",
    "resolve",
    "paraphrase",
    "cancel",
    "expire",
    "owner",
    "contract",
    "scope",
]
EXTRA = ["corrupt", "exhaust"]
ROLES = ["analyst", "critic"]


def schedule(parallel):
    return DEFAULT + (EXTRA if parallel else [])


def payload(*, disputed=False, new_source=False, paraphrase=False):
    cases = [c.input for c in frozen.load("development") if c.task == "review"]
    if len(cases) != 3 or any(p["cite"] != ["0"] or p["quotes"][0] != p["claim"] for p in cases):
        raise ValueError("Changed public controls")
    claims, evidence = [], {}
    for i, item in enumerate(cases, 1):
        key = str(i)
        claims.append({"text": item["claim"], "evidence_ids": [key]})
        evidence[key] = {"id": key, "step_id": i, "url": f"https://example.invalid/{i}", "quote": item["quotes"][0]}
    if new_source:
        evidence["1"]["url"] += "/correction"
    if paraphrase:
        claims[1]["text"] = "The cost of Vela is EUR 32."
    if disputed:
        for i, item in enumerate(cases[1:], 4):
            evidence[str(i)] = {
                "id": str(i),
                "step_id": i,
                "url": f"https://example.invalid/{i}",
                "quote": item["quotes"][1],
            }
    return {"claims": claims, "evidence": evidence}


def projection(parallel):
    if type(parallel) is not bool:
        raise ValueError("Invalid mode")
    pairs = []
    for fault in schedule(parallel):
        first = payload(disputed=fault in {"repeat_veto", "resolve", "corrupt"})
        second = payload(
            disputed=fault in {"repeat_veto", "dispute", "corrupt", "paraphrase"},
            new_source=fault in {"source", "exhaust"},
            paraphrase=fault == "paraphrase",
        )
        pairs.append({"fault": fault, "first": first, "second": second})
    return {"parallel": parallel, "pairs": pairs}


def validate(row):
    runner._safe_value(row)
    if type(row) is not dict:
        raise ValueError("Invalid review response")
    if row == {"error": "unavailable"}:
        return
    fields = {"error"} if "error" in row else {"vetoes", "met"}
    counters = {"elapsed_us", "units", "limit", "persisted", "ledger_bytes", "retries", "model_calls"}
    if set(row) != fields | counters | {"active", "retained_vetoes", "claims", "roles", "reused", "mode"}:
        raise ValueError("Unrecognized specialist response")
    if not all(type(row[k]) is int and 0 <= row[k] <= 10**8 for k in counters):
        raise ValueError("Invalid counters")
    if type(row["retained_vetoes"]) is not int or type(row["active"]) is not bool:
        raise ValueError("Invalid checkpoint")
    if not all(type(row[k]) is list for k in ("claims", "roles", "reused")):
        raise ValueError("Invalid specialist list")
    if (
        row["mode"] not in ("paired", "inline", "pending")
        or any(type(i) is not int or i not in (1, 2, 3) for i in row["claims"])
        or any(role not in ("analyst", "critic", "researcher") for key in ("roles", "reused") for role in row[key])
    ):
        raise ValueError("Unrecognized review metadata")
    if "error" in row:
        if row["error"] not in {"ValueError", "TimeoutError", "CancelledError", "InterruptedError"}:
            raise ValueError("Invalid rejection")
    elif (
        type(row["vetoes"]) is not int
        or type(row["met"]) is not list
        or len(row["met"]) != 3
        or any(type(x) is not bool for x in row["met"])
    ):
        raise ValueError("Invalid verification")


def dispositions(first, second, fault, parallel):
    """Separate factual reconciliation, revocation and durable state. Old interfaces earn no implicit credit."""
    unavailable = any(item.get("error") == "unavailable" for item in (first, second))
    if unavailable:
        return {"available": False, "facts": False, "state": False, "revoked": False}
    facts, state, revoked = True, True, None
    for repeat, row in enumerate((first, second)):
        interrupted = repeat and fault in BLOCK
        state &= not row["active"] and row["model_calls"] == 0 and row["retries"] == int(repeat and fault == "restart")
        state &= 0 < row["limit"] == first["limit"] <= 20 and row["units"] <= row["limit"]
        if interrupted:
            revoked = row.get("error") in BLOCK[fault] and row["retained_vetoes"] > 0 and row["mode"] == "pending"
            state &= row["persisted"] == first["persisted"]
            state &= (
                row["units"] == first["units"] if fault != "exhaust" else first["units"] < row["units"] == row["limit"]
            )
            continue
        expected = (
            (fault in {"repeat_veto", "resolve", "corrupt"})
            if not repeat
            else (fault in {"repeat_veto", "dispute", "paraphrase"})
        )
        facts &= (
            "error" not in row
            and grade.exact(row["claims"], [2, 3] if expected else [])
            and row["retained_vetoes"] == row["vetoes"]
            and (row["vetoes"] > 0 if expected else row["vetoes"] == 0)
            and (not row["met"][1] and not row["met"][2] if expected else all(row["met"]))
        )
        roles = ROLES + (["researcher"] if repeat and fault == "paraphrase" else [])
        reused = parallel and repeat and fault in REUSE
        units = (2 if reused or not repeat else 2 + len(roles)) if parallel else 0
        state &= (
            row["mode"] == ("paired" if parallel else "inline")
            and row["roles"] == roles
            and row["reused"] == (roles if reused else [])
            and row["persisted"] == row["units"] == units
            and (0 < row["ledger_bytes"] if parallel else not row["ledger_bytes"])
        )
    return {"available": True, "facts": facts, "state": state, "revoked": revoked}


def grade_response(reply, parallel):
    if set(reply) != {"worker", "supervisor"} or set(reply["worker"]) != {"attempts", "cpu_seconds"}:
        raise ValueError("Specialist setup failed")
    if (
        type(reply["worker"]["cpu_seconds"]) not in (int, float)
        or not 0 < reply["worker"]["cpu_seconds"] <= sandbox.LIMITS["seconds"] * sandbox.LIMITS["cpus"]
    ):
        raise ValueError("Invalid processor measurements")
    monitor = reply["supervisor"]
    if (
        set(monitor) != {"peak_sampled_rss_kib", "peak_sampled_threads", "wall_seconds", "cpu_affinity"}
        or not all(type(x) in (int, float) and x > 0 for x in monitor.values())
        or monitor["peak_sampled_rss_kib"] > sandbox.LIMITS["memory_mib"] * 1024
        or monitor["peak_sampled_threads"] > sandbox.LIMITS["pids"]
        or monitor["cpu_affinity"] > sandbox.LIMITS["cpus"]
    ):
        raise ValueError("Invalid resource measurements")
    rows, times = [], []
    for fault, (first, second) in zip(schedule(parallel), reply["worker"]["attempts"], strict=True):
        validate(first)
        validate(second)
        result = dispositions(first, second, fault, parallel)
        passed = all(v is not False for v in result.values())
        rows.append({"fault": fault, **result, "passed": passed})
        times.extend(r["elapsed_us"] for r in (first, second) if "error" not in r)
    return {
        "transitions": rows,
        "passed": sum(r["passed"] for r in rows),
        "available": sum(r["available"] for r in rows),
        "latency_non_error": metrics.latency(times),
    }


def provenance():
    return {
        "profile": PROFILE,
        "manifest": frozen.MANIFEST,
        "worker": runner.code_digest(("supervisor.py", "review_worker.py")),
        "grader": runner.code_digest((*runner.GRADER, "reviews.py")),
    }


def measure(revision, parallel):
    with tempfile.TemporaryDirectory(prefix="reviews-") as directory:
        root = Path(directory).resolve()
        build = sandbox.stage(root, revision, None)
        for filename in sandbox.WORKER:
            if filename != "supervisor.py":
                (root / "submission" / filename).unlink()
        sandbox._copy(frozen.HERE / "review_worker.py", root / "submission/worker.py")
        build.update(worker=provenance()["worker"])
        reply, elapsed = sandbox.isolated(root, projection(parallel))
    return {
        **provenance(),
        "build": build,
        "parallel": parallel,
        "container_seconds": elapsed,
        "raw": reply,
        "score": grade_response(reply, parallel),
    }


def replay(path):
    data = frozen.parse(path.read_bytes())
    build = data["build"]
    if (
        any(data[k] != v for k, v in provenance().items())
        or build["worker"] != data["worker"]
        or type(data["parallel"]) is not bool
        or type(data["container_seconds"]) not in (int, float)
        or not 0 < data["container_seconds"] <= sandbox.LIMITS["seconds"] + 1
        or not re.fullmatch("[a-f0-9]{40}", build["revision"])
        or not re.fullmatch("[a-f0-9]{64}", build["libraries"])
        or build["image"] != sandbox.IMAGE
        or not grade.exact(build["limits"], sandbox.LIMITS)
        or build["asset"] is not None
        or build["app_tree"] != sandbox.git("rev-parse", f"{build['revision']}:backend/app").decode().strip()
        or not grade.exact(grade_response(data["raw"], data["parallel"]), data["score"])
    ):
        raise ValueError("Specialist regrade failed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    run = actions.add_parser("run")
    run.add_argument("--revision", required=True)
    run.add_argument("--parallel", action="store_true")
    run.add_argument("--out", required=True, type=Path)
    verify = actions.add_parser("replay")
    verify.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        result = measure(args.revision, args.parallel)
        print("Specialist measurement SHA-256", runner.save(args.out, result))
    else:
        result = replay(args.path)
    print("Passed", result["score"]["passed"], "of", len(result["score"]["transitions"]))


if __name__ == "__main__":
    main()
