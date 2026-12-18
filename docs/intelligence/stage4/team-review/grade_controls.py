"""Score forced interruptions and summarize the existing coordination regression controls."""
from collections import defaultdict
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def timing(rows):
    result = {}
    for metric in ("elapsed_ms", "cpu_ms"):
        samples = sorted(row[metric] for row in rows)
        require(all(math.isfinite(x) and x > 0 for x in samples), "invalid timing")
        result[metric] = {"median": round(statistics.median(samples), 4),
                          "p95": round(samples[math.ceil(.95 * len(samples)) - 1], 4)}
    return result


def interruptions(doc):
    for line in (HERE / "INPUTS").read_text().splitlines():
        sha, filename = line.split()
        require(digest(HERE / filename) == sha, "changed " + filename)
    require(doc["inputs_sha256"] == digest(HERE / "cases.jsonl")
            and doc["probe_sha256"] == digest(HERE / "probe.py")
            and doc["harness_sha256"] == digest(HERE / "replay.py"), "changed study")
    labels = json.loads((HERE / "labels.json").read_text())
    paths = [("o03", None), ("o04", None), ("o04", "o03")]
    expected = set(product(paths, [3, 64], [False, True], range(5)))
    rows = doc["episodes"]
    actual = {((r["key"], r["extra"]), r["observations"], r["parallel"], r["trial"]) for r in rows}
    require(len(expected) == len(rows) and expected == actual, "incomplete interruption sample")
    require(not any(doc[k] for k in ("inference_usd", "provider_tokens", "provider_calls")), "provider use")
    grouped = defaultdict(list)
    for row in rows:
        mode = "paired" if row["parallel"] else "inline"
        first, retry, count = row["first"], row["retry"], row["observations"]
        stable = row["extra"] is None
        require(first["observations"] == count and retry["observations"] == count + int(not stable),
                "observation count")
        require(first["roles"] == retry["roles"] and first["roles"][:2] == ["analyst", "critic"], "roles")
        for check in first, retry:
            require(check["mode"] == mode and check["accepted"] == (check["vetoes"] == 0), "inconsistent review")
        units = len(first["roles"]) if row["parallel"] else 0
        require(first["units"] == units and retry["units"] == (units if stable else 2 * units), "wrong debit")
        reused = first["roles"] if row["parallel"] and stable else []
        require(not first["reused"] and retry["reused"] == reused, "wrong reuse")
        target = labels[row["extra"] or row["key"]]
        row["correct"] = first["accepted"] == labels[row["key"]] and retry["accepted"] == target
        row["false_accept"] = retry["accepted"] and not target
        row["cycle"] = {k: sum(r[k] for r in (first, row["recovery"], retry)) for k in ("cpu_ms", "elapsed_ms")}
        path = "stable" if stable else "changed"
        grouped[f"{mode}_{count}_{path}"].append(row)
    return {name: {"n": len(group), "correct": sum(r["correct"] for r in group),
                   "retry_false_accepts": sum(r["false_accept"] for r in group),
                   "retry_reused": sum(len(r["retry"]["reused"]) for r in group),
                   "total_units": sum(r["retry"]["units"] for r in group),
                   **{stage: timing([r[stage] for r in group]) for stage in ("first", "recovery", "retry", "cycle")}}
            for name, group in grouped.items()}


def controls(doc):
    require(doc["harness_sha256"] == digest(HERE.parents[3] / "scripts/benchmark_stage4_coordination.py"),
            "changed control harness")
    require(not any(doc[k] for k in ("model_calls", "tokens", "inference_cost_usd")), "provider use")
    pressure = "batches" in doc
    data = doc["batches" if pressure else "attempts"]
    out = {}
    for mode in ("inline", "paired"):
        measured = [row for row in data if row["mode"] == mode]
        rows = [r for batch in measured for r in batch["attempts"]] if pressure else measured
        require(len(rows) == (20 if pressure else 50), "missing legacy controls")
        require(all(row["units"] == (2 if mode == "paired" else 0) for row in rows), "legacy charge")
        out[mode] = {"n": len(rows), "correct": sum(row["accepted"] == row["expected_accept"] for row in rows),
                     "timing_unit": "batch" if pressure else "review", **timing(measured)}
        if pressure:
            out[mode]["reviews_per_second"] = round(len(rows) * 1000 / sum(b["elapsed_ms"] for b in measured), 3)
    if not pressure:
        require(len(doc["faults"]) == 5, "missing fault controls")
        out["faults"] = {row["fault"]: row["passed"] for row in doc["faults"]}
    return out


def score(path):
    doc = json.loads(path.read_bytes())
    require(doc["io_workers"] == 4 and doc["browser_actions"] == 0, "unexpected configuration")
    result = interruptions(doc) if "episodes" in doc else controls(doc)
    return {"trace_sha256": digest(path), "revision": doc["revision"], **result}


def sensitivity(files):
    """Pool the two adjacent runs of each revision, with unchanged inputs."""
    result = {}
    for label in ("base", "final"):
        runs = [json.loads(files[f"pressure-{label}-{part}.json"].read_bytes()) for part in ("a", "b")]
        require(all(runs[0][k] == runs[1][k] for k in ("revision", "seed", "case_digest")), "mismatched repeats")
        for mode in ("inline", "paired"):
            batches = [batch for run in runs for batch in run["batches"] if batch["mode"] == mode]
            require(len(batches) == 10 and all(len(b["attempts"]) == 4 for b in batches), "invalid pressure runs")
            correct = sum(r["accepted"] == r["expected_accept"] for b in batches for r in b["attempts"])
            result[f"{label}_{mode}"] = {
                "n": 40, "correct": correct, "batches": len(batches), **timing(batches),
                "mean_batch_cpu_ms": round(statistics.mean(b["cpu_ms"] for b in batches), 4),
                "reviews_per_second": round(40000 / sum(b["elapsed_ms"] for b in batches), 4),
            }
    return result


if __name__ == "__main__":
    files = {Path(f).name: Path(f) for f in sys.argv[1:]}
    results = {name: score(path) for name, path in files.items()}
    if "pressure-base-a.json" in files:
        results["pressure_sensitivity"] = sensitivity(files)
    print(json.dumps(results, indent=2, sort_keys=True))
