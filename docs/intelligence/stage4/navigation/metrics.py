"""Summarize complete paired archives, retaining denials separately."""
import json
import math
from pathlib import Path
import statistics
import sys

from study import REVISIONS, COMPATIBILITY, CONTROLS


def timings(trials):
    times = sorted(t["elapsed_ms"] for t in trials)
    return {"n": len(times), "median_ms": round(statistics.median(times), 2),
            "p95_ms": times[math.ceil(len(times) * 0.95)-1]}


def metrics(data):
    variants = data["revisions"]
    if variants not in (REVISIONS, COMPATIBILITY) or len(data["observations"]) != 2*len(variants):
        raise ValueError("Incomplete revision comparison")
    totals = {}
    for label in variants:
        runs = [row for row in data["observations"] if row["variant"] == label]
        expected = [(case, ok) for case in CONTROLS for ok in (True, False)]
        if [row["order"] for row in runs] != ["primary", "paired"] or any(
            [(item["case"], item["permitted"]) for item in row["controls"]] != expected
            or [r["path"] for r in row["resources"]] != ["/allowed", "/deny", "/excluded", "/hop"]
            or len(row["batches"]) != 5 for row in runs
        ):
            raise ValueError("Missing or reordered observations")
        controls = [item for row in runs for item in row["controls"]]
        resources = [item for row in runs for item in row["resources"]]
        batches = [item for row in runs for item in row["batches"]]
        allowed = [item for item in controls if item["permitted"]]
        denied = [item for item in controls if not item["permitted"]]
        totals[label] = {
            "allowed_verified": sum(item["passed"] for item in allowed),
            "denied_without_contact": sum(item["passed"] for item in denied),
            "improper_success": sum(item["accepted"] and not item["passed"] for item in controls),
            "forbidden_document_requests": sum(item["hop_counts"][-1] for item in controls),
            "forbidden_asset_requests": sum(item["reached_excluded"] for item in resources),
            "ordinary_asset_ok": sum(item["code"] == 200 for item in resources if item["path"] == "/allowed"),
            "permitted_redirect_asset_ok": sum(item["code"] == 200 for item in resources if item["path"] == "/hop"),
            "all_allowed_attempts": timings(allowed), "all_denied_attempts": timings(denied),
            "ordinary_batches": timings(batches), "exact_batches": sum(item["exact"] for item in batches),
            "peak_self_kib": max(row["peak_self_kib"] for row in runs),
            "peak_child_kib": max(row["peak_child_kib"] for row in runs),
        }
    return totals


if __name__ == "__main__":
    print(json.dumps(metrics(json.loads(Path(sys.argv[1]).read_text())), indent=2))
