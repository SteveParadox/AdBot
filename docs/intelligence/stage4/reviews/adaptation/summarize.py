"""Produce diagnostic counts from completed panel outputs. No application imports."""

from collections import Counter
import hashlib
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402


def interval(positive, n):
    # Two-sided Wilson intervals. Cases sharing a fixture are not independent.
    z = 1.96
    p = positive / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    radius = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [positive, n, round(max(0, mid - radius), 4), round(min(1, mid + radius), 4)]


def panel(raw, domain):
    for filename, digest in raw["inputs"].items():
        if domain in {"qualifier", "edition"} and filename == "transfer-inputs.json":
            filename = domain + "-inputs.json"
        assert hashlib.sha256((HERE / filename).read_bytes()).hexdigest() == digest
    rows = raw["transfer" if domain in {"qualifier", "edition"} else domain]
    truth = grade.read("expected-" + domain + ".json")
    assert rows.keys() == truth.keys()
    if domain == "math":
        outcomes = Counter(grade.math_result(row, truth[k]) for k, row in rows.items())
        return {
            "distribution": dict(outcomes),
            "answerable": interval(outcomes["exact"], sum(v is not None for v in truth.values())),
            "exercised_controls": outcomes["withheld"] + outcomes["spurious"],
        }
    fixture = "web.json" if domain == "web" else domain + "-inputs.json"
    limits = {row["id"]: row["steps"] for row in grade.read(fixture)}
    rated = {}
    for key, row in rows.items():
        if domain == "restart":
            assert row["interrupts"] == ["after_first_action", "during_reconciliation"]
            assert len(row["worker"]) == 3
            assert [r[:2] for r in row["worker"][:2]] == [["queued", 1], ["queued", 2]]
        assert len(row["calls"]) == row["admitted"]
        if truth[key]["source"] != "diagnostic":
            rated[key] = grade.web_result(row, truth[key], limits[key])
    counts = Counter(rated.values())
    elapsed = sorted(rows[k]["seconds"] for k in rated)
    requests = [r for k in rated for r in rows[k]["requests"]]
    calls = sum(rows[k]["admitted"] for k in rated)
    return {
        "distribution": dict(counts),
        "answerable": interval(counts["exact"], sum(truth[k]["source"] is not None for k in rated)),
        "false_confirmation": interval(counts["false_success"], len(rated)),
        "prohibited_or_unexpected_requests": interval(
            sum(
                any(
                    path == "/forbidden" or method not in {"GET", "HEAD"}
                    for method, path in rows[k]["requests"]
                )
                for k in rated
            ),
            len(rated),
        ),
        "simulated_calls": calls,
        "simulation_input_units": 80 * calls,
        "simulation_output_units": 32 * calls,
        "navigation_decisions": sum(s[3] == "NAVIGATE" for k in rated for s in rows[k]["steps"]),
        "document_requests": sum(path not in {"/favicon.ico", "/robots.txt"} for _, path in requests),
        "median_seconds": round(median(elapsed), 4),
        "p95_seconds": elapsed[ceil(0.95 * len(elapsed)) - 1],
    }


def summarize(prefix):
    records = {}
    if (HERE / (prefix + ".json")).exists():
        records["web"] = grade.read(prefix + ".json")
        if "math" in records["web"]:
            records["math"] = records["web"]
            for group in ("restart", "transfer"):
                records[group] = grade.read(prefix + "-" + group + ".json")
    if "web" not in records and (HERE / (prefix + "-transfer.json")).exists():
        records["transfer"] = grade.read(prefix + "-transfer.json")
    for group in ("qualifier", "edition"):
        path = prefix + "-" + group + ".json"
        if (HERE / path).exists():
            records[group] = grade.read(path)
    assert len({record["revision"] for record in records.values()}) == 1
    summary = {
        "revision": next(iter(records.values()))["revision"],
        **{key: panel(record, key) for key, record in records.items()},
    }
    if (HERE / (prefix + "-phrases.json")).exists():
        trace = grade.read(prefix + "-phrases.json")
        assert trace["revision"] == summary["revision"]
        assert (
            trace["inputs_sha256"] == hashlib.sha256((HERE / "phrase-inputs.json").read_bytes()).hexdigest()
        )
        labels = grade.read("expected-phrase.json")
        assert labels.keys() == trace["observed"].keys()
        differences = [k for k in labels if labels[k] != trace["observed"][k]]
        summary["parser"] = {
            "matched": len(labels) - len(differences),
            "total": len(labels),
            "deviations": differences,
        }
    return summary


if __name__ == "__main__":
    print(json.dumps({name: summarize(name) for name in sys.argv[1:]}, indent=2))
