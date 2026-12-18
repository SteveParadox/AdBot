"""Read matching full replays and summarize independent controls. Does not use application code."""
import hashlib
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def evaluate(path):
    row = json.loads(path.read_text())
    if row["harness"] != sha(HERE / "replay.py"):
        raise ValueError("Mismatched replay revision in " + str(path))
    result = {"file": path.name, "sha256": sha(path), "database": row["database"], "checkout": row["checkout"],
              "migrations": row["schema"]["alembic_check"], "heartbeat": row["heartbeat"]["passed"],
              "concurrent_failures": [k for k,v in row["concurrent"].items() if not v["passed"]],
              "terminal_failures": [v["case"] for v in row["worker"] if not v["passed"]]}
    if "ancillary" in row:
        result["ancillary"] = row["ancillary"]["passed"]
    for group in ("evidence", "capture_to_worker"):
        actual = {}
        for item in row[group]:
            actual.setdefault(item["case"], {})[item["mode"]] = item["passed"]
        result[group] = {
            "cases": len(actual),
            "inline_passes": sum(v["inline"] for v in actual.values()),
            "paired_passes": sum(v["paired"] for v in actual.values()),
            "disagreements": [k for k, v in actual.items() if v["inline"] != v["paired"]],
            "both_failed": [k for k, v in actual.items() if not any(v.values())],
        }
    for paired in (False, True):
        mode = "paired" if paired else "inline"
        batches = [b for b in row["pressure"] if b["paired"] == paired]
        trials = [trial for batch in batches for trial in batch["decisions"]]
        result[mode] = {
            "n": len(trials), "passed": sum(t["passed"] for t in trials),
            "median_ms": round(statistics.median(t["ms"] for t in trials), 3),
            "max_ms": max(t["ms"] for t in trials),
            "mean_process_ms": round(sum(b["cpu_ms"] for b in batches)/len(trials), 3),
            "units_sum": sum(t["units"] for t in trials),
            "max_state_bytes": max(t["json_bytes"] for t in trials),
        }
    return result

if __name__ == "__main__":
    files = sys.argv[1:] or [f"{tree}-{db}.json" for db in ("sqlite", "postgres") for tree in ("main", "verify-i0")]
    print(json.dumps([evaluate(Path(path)) for path in files], indent=2))
