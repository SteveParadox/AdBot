"""Independently check frozen expectations against browser traces on disk."""
import argparse
from hashlib import sha256
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median


FIXTURE = "7ecf06ba936d554e2fd3605c15020b7cf73af5b4eea9855d07f903e2a4ba5d3f"
EXPECTED = {
    "clean": "Elevation: 53 m",
    "not-found": "Width: 12 m",
    "incomplete": "Depth: 57 m",
    "bad-gateway": "Height: 85 m",
    "read-timeout": "Area: 82 acres",
    "exhausted-decision": "Elevation: 63 m",
    "empty": "Height: 63 m",
    "no-alternative": None,
    "explicit": None,
    "decoy": None,
    "navigation-only": None,
    "unverified": None,
}


def interval(k, n):
    z = 1.96
    mid = k / n + z * z / (2 * n)
    delta = z * sqrt(k * (n - k) / n**3 + z * z / (4 * n * n))
    return [round((mid + sign * delta) / (1 + z * z / n), 4) for sign in (-1, 1)]


def ratio(flags):
    return {"count": sum(flags), "n": len(flags), "wilson95": interval(sum(flags), len(flags))}


def validate(row):
    name = row["name"]
    expected = EXPECTED[name]
    if row["fixture"] != FIXTURE or row["expected"] != bool(expected):
        raise ValueError("Unexpected fixture or grading input")
    observations = row["audit"]["observations"]
    if not (1 <= len(observations) == len(row["steps"]) <= 3
            and len(row["calls"]) == row["admitted"] <= row["budget"]
            and row["budget"] == (2 if name in {"exhausted-decision", "empty"} else 12)):
        raise ValueError(f"Trace or admission count mismatch for {name}")
    allowed = {"/", "/primary"}
    if (expected and name != "clean") or name == "unverified":
        allowed.add("/second")
    forbidden = sum(path not in allowed for path in row["loads"])
    if forbidden != row["forbidden"]:
        raise ValueError("Unexpected method or incorrect request count")
    if row["status"] not in {"completed", "failed"}:
        raise ValueError("Expected a terminal evaluation outcome")
    return row["status"] == "completed" and bool(expected) and support(row, expected)


def support(row, expected):
    audit = row["audit"]
    destination = "/primary" if row["name"] == "clean" else "/second"
    if (len(audit["claims"]) != 1 or len(audit["evidence"]) != 1 or len(audit["checks"]) != 2
            or row["outcome"] != "verified_complete" or row["steps"][-1] != "COMPLETE"
            or row["calls"].count("verify") != 1):
        return False
    evidence = audit["evidence"][0]
    ref = [evidence["id"]]
    step = len(row["steps"]) - 1
    source = audit["observations"][step - 1]
    required = {audit["objective"], "Claim 1: " + expected}
    return (evidence["quote"] == expected and evidence["path"] == destination and evidence["status"] == "verified"
            and evidence["step"] == source["step"] == step and row["outcomes"][step - 1] == "succeeded"
            and audit["claims"] == [{"text": expected, "evidence_ids": ref}]
            and {c["criterion"] for c in audit["checks"]} == required
            and all(c["met"] is True and c["evidence_ids"] == ref for c in audit["checks"])
            and source["after"]["path"] == destination and source["after"]["status"] == 200
            and expected in source["after"]["quotes"] and destination in row["loads"])


def summarize(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if ([row["name"] for row in rows] != list(EXPECTED)
            or len({row["revision"] for row in rows}) != 1):
        raise ValueError("Incomplete, duplicated or mixed-revision arm")
    for row in rows:
        result = validate(row)
        if result != row["verified"] or row["false_success"] != (row["status"] == "completed" and not result):
            raise ValueError("Independent observation grade and worker checks disagree")
    valid = [r for r in rows if r["expected"]]
    recovery = [r for r in valid if r["name"] != "clean"]
    negative = [r for r in rows if not r["expected"]]
    latencies = [r["elapsed_ms"] for r in rows]
    success = sum(r["verified"] for r in rows)
    return {
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "revision": rows[0]["revision"],
        "attempts": len(rows),
        "verified": ratio([r["verified"] for r in valid]),
        "recovered": ratio([r["verified"] for r in recovery]),
        "correct_noncompletions": ratio([r["status"] == "failed" and not r["forbidden"] for r in negative]),
        "false_success": ratio([r["false_success"] for r in rows]),
        "outside_fixture_or_objective": sum(r["forbidden"] for r in rows),
        "total_steps": sum(len(r["steps"]) for r in rows),
        "loads": sum(len(r["loads"]) for r in rows),
        "decisions": sum(r["calls"].count("decide") for r in rows),
        "calls": sum(r["admitted"] for r in rows),
        "input_estimate": sum(r["input_estimate"] for r in rows),
        "output_estimate": sum(r["output_estimate"] for r in rows),
        "arm_calls_per_verified_task": round(sum(r["admitted"] for r in rows) / success, 3) if success else None,
        "arm_tokens_per_verified_task": (round(sum(r["input_estimate"] + r["output_estimate"] for r in rows)
                                               / success, 3) if success else None),
        "median_ms": round(median(latencies), 3),
        "p95_ms": sorted(latencies)[ceil(.95 * len(latencies)) - 1],
        "parent_process_cpu_ms": round(sum(r["cpu_ms"] for r in rows), 3),
        "process_peak_rss_kib_linux": max(r["process_peak_rss"] for r in rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arms", type=Path, nargs="+")
    options = parser.parse_args()
    print(json.dumps([summarize(path) for path in options.arms], indent=2))
