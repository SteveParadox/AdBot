"""Regrade public development controls without loading AdBot or a model."""
import json
from math import ceil
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parent / "raw" / "subjects"


def observations(kind, row):
    if kind in {"subjects", "properties"}:
        return row["subject"] == row["quoted_actor"], row["publishable"]
    if kind == "basis":
        return row["requested"] == row["observed"], row["publishable"]
    if kind == "format_worker":
        valid = (row["variant"] == "same"
                 or row["variant"] == "unrelated" and row["proposal"] == "display")
        assert row["both_seen"] and row["status"] in {"completed", "failed"}
        assert row["publishable"] == (row["status"] == "completed")
        return valid, row["publishable"]
    return row["expected"], not row["gaps"]


def score(kind, rows):
    results = [observations(kind, row) for row in rows]
    values = {
        "attempts": len(results), "correct": sum(a == b for a, b in results),
        "valid": sum(a for a, _ in results), "false_approvals": sum(b and not a for a, b in results),
        "missed_valid": sum(a and not b for a, b in results),
    }
    if kind == "format_worker":
        elapsed = sorted(row["elapsed_ms"] for row in rows)
        values.update(
            median_ms=round(median(elapsed), 3), p95_ms=elapsed[ceil(len(elapsed) * .95) - 1],
            page_loads=sum(row["page_loads"] for row in rows),
            simulated_requests=sum(len(row["simulated_calls"]) for row in rows),
            retained_in_failed_result=sum(row["published"] and row["status"] == "failed" for row in rows),
        )
    return values


def compare(pairs, counts):
    for kind, count in counts.items():
        left, right = (pairs[arm][kind] for arm in ("before", "after"))
        assert len(left) == len(right) == count
        for old, new in zip(left, right, strict=True):
            assert observations(kind, old)[0] == observations(kind, new)[0]
            for key in ("subject", "quoted_actor", "pattern", "layout", "variant", "proposal", "requested",
                        "observed", "offered", "pair", "objective", "actor", "quote"):
                assert old.get(key) == new.get(key)
    return {arm: {"revision": pairs[arm]["revision"],
                  **{kind: score(kind, pairs[arm][kind]) for kind in counts}} for arm in ("before", "after")}


def regression_checks():
    report = json.loads((ROOT / "qualified_checks.json").read_text())
    result = {arm: {"revision": report[arm]} for arm in ("before", "after")}
    for module, count in (("test_attributed_measurements.py", 33), ("test_qualified_measurements.py", 17)):
        checks = report["modules"][module]["checks"]
        assert len(checks) == len({entry["id"] for entry in checks}) == count
        for arm in result:
            assert all(type(entry[arm]) is bool for entry in checks)
            result[arm][module] = {"cases": count, "passed": sum(entry[arm] for entry in checks)}
    return result


if __name__ == "__main__":
    public = json.loads((ROOT / "decisions.json").read_text())
    names = {arm: json.loads((ROOT / f"names-{arm}.json").read_text()) for arm in ("before", "after")}
    grades = {
        "review": compare(public, {"subjects": 48, "properties": 32, "basis": 16, "format_worker": 18}),
        "coverage": compare(names, {"names": 192, "details": 12}),
        "regression_checks": regression_checks(),
    }
    print(json.dumps(grades, indent=2))
