"""Summarize the frozen mock-provider runs without adding SQL snapshots together."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parent


def collect(path):
    data = json.loads(path.read_text())
    profile = path.with_suffix(".profile.json")
    if profile.exists() and json.loads(profile.read_text())["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError(f"Profile digest differs from {path.name}")
    rows = {(row["case"], row["trial"]): row for row in data["observations"]}
    if len(rows) != len(data["observations"]) or len(rows) != data["attempts"]:
        raise ValueError(f"Missing or duplicate observations in {path.name}")
    return data["harness_sha256"], rows


def aggregate(rows):
    rows = list(rows)
    times = sorted(r["elapsed_ms"] for r in rows if "elapsed_ms" in r)
    usage = Counter()
    for row in rows:
        usage.update(row.get("usage", {}))
    return {
        "distinct_probes": len({r["case"] for r in rows}),
        "attempts": len(rows),
        "unsupported": sum(r.get("unsupported", False) for r in rows),
        "satisfied": sum(r["success"] for r in rows),
        "wire_dispatches": sum(r.get("dispatches", 0) for r in rows),
        "wire_bytes": sum(r.get("accounting", {}).get("wire_bytes", 0) for r in rows),
        "admissions": sum(r.get("accounting", {}).get("admissions", 0) for r in rows),
        "settlement_callbacks": sum(r.get("settlements", 0) for r in rows),
        "usage": dict(sorted(usage.items())),
        "latency_n": len(times),
        "median_ms": median(times),
        "p95_ms": times[(95 * len(times) - 1) // 100],
    }


def main():
    runs = {name: collect(ROOT / f"{name}.json") for name in ("before", "before-replay", "after")}
    harness, baseline = runs["before"]
    if any(sha != harness or rows.keys() != baseline.keys() for sha, rows in runs.values()):
        raise ValueError("Harness or attempted probe sets differ")
    paired = [key for key in baseline if all(not rows[key].get("unsupported") for _, rows in runs.values())]
    print(json.dumps({
        "harness_sha256": harness,
        "all": {name: aggregate(rows.values()) for name, (_, rows) in runs.items()},
        "matched": {name: aggregate(rows[key] for key in paired) for name, (_, rows) in runs.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
