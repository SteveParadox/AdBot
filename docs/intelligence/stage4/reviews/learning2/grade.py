"""Validate host-side probe rows and summarize literal versus contextual success."""
import argparse
from collections import defaultdict
from itertools import groupby
import json
import math
from pathlib import Path
from statistics import median


def load(paths):
    for path in paths:
        if not path.stat().st_size:
            raise ValueError(f"Empty campaign {path.name}")
        seen = set()
        with path.open(encoding="utf-8") as source:
            for line in source:
                row = json.loads(line)
                key = (row["group"], row["case"])
                if key in seen or not all(key):
                    raise ValueError(f"Repeated or empty case in {path.name}")
                seen.add(key)
                actual = row["observed"]
                expected = row["expected"]
                check = {k: actual[k] for k in expected}
                matched = json.dumps(check, sort_keys=True) == json.dumps(expected, sort_keys=True)
                if not expected or row.get("pass") is not matched:
                    raise ValueError(f"Invalid grade in {path.name}")
                yield row


def cost(rows):
    times = sorted(r["elapsed_ms"] for r in rows)
    return {
        "tasks": len(rows),
        "calls": sum(len(r["calls"]) for r in rows),
        "input_bytes": sum(r.get("input_bytes", r.get("model_input_json_bytes", 0)) for r in rows),
        "median_ms": round(median(times), 3),
        "p95_ms": times[math.ceil(len(times) * .95) - 1],
        **({key: round(sum(r[key] for r in rows), 3) for key in ("cpu_ms", "input_estimate", "output_estimate")}
           if all("cpu_ms" in r for r in rows) else {}),
    }


def results(rows):
    grouped = {}
    for kind, stream in groupby(sorted(rows, key=lambda r: r["group"]), key=lambda r: r["group"]):
        items = list(stream)
        group = {"checks": len(items), "passed": sum(r["pass"] for r in items),
                 "misses": sorted(r["case"] for r in items if not r["pass"])}
        by_mode = defaultdict(list)
        for row in items:
            by_mode[row["observed"].get("mode")].append(row)
        if kind in {"comparison", "field_transfer", "table_transfer"}:
            group["arms"] = {}
            for mode, tests in sorted(by_mode.items()):
                actual = [row["observed"] for row in tests]
                arm = {**cost(actual), "proposals": sum(r["proposed"] for r in actual)}
                if kind == "comparison":
                    positives = [r for r in tests if r["expected"]["complete"]]
                    negatives = [r for r in tests if not r["expected"]["complete"]]
                    arm.update(positive_count=len(positives), negative_count=len(negatives),
                               verified_positive=sum(r["observed"]["complete"] and r["observed"]["verified"]
                                                     for r in positives),
                               false_completion=sum(r["observed"]["complete"] for r in negatives))
                else:
                    arm.update(verified=sum(r["verified"] for r in actual),
                               false_completion=sum(r["false_success"] for r in actual))
                    if all("untyped" in r for r in actual):
                        arm["structurally_readable"] = sum(r["untyped"] for r in actual)
                group["arms"][mode] = arm
        grouped[kind] = group
    return grouped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    rows = list(load(args.inputs))
    print(json.dumps(results(rows), indent=2, sort_keys=True))
    # A completed browser driver can produce adverse findings.
    if not rows or not all(row["pass"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
