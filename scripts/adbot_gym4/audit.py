"""Fail closed on incomplete measurements while preserving the original frozen transcript."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from . import frozen, runner


def inspect(cases, trial):
    """Postflight only. No labels or outcomes are rewritten in the signed-off report."""
    by_id = {c.id: c for c in cases}
    availability, exceptions, invalid = Counter(), Counter(), Counter()
    methods = Counter()
    for row in trial["rows"]:
        case = by_id[row["id"]]
        if "error" in row:
            if row["error"] == "unavailable":
                availability[case.task] += 1
                if case.domain in {"semantic_classification", "semantic_consistency"}:
                    invalid["not_supported"] += 1
            else:
                exceptions[case.task] += 1
            continue
        if case.task not in {"membership", "matrix"}:
            continue
        value = row.get("actual")
        size = 1 if case.task == "membership" else len(case.input["items"])
        if not isinstance(value, list) or len(value) != size:
            invalid["missing_decisions"] += 1
            continue
        for item in value:
            if (
                not isinstance(item, dict)
                or item.get("prediction") not in ("match", "nonmatch", "unknown")
                or not isinstance(item.get("method"), str)
                or not item["method"].strip()
            ):
                invalid["invalid_decision"] += 1
                continue
            method = item["method"].strip().casefold()
            methods[method] += 1
            # A failed classifier must never get credit for a coincidentally correct abstention.
            if method in ("unavailable", "error", "failure", "timeout"):
                invalid["in_band_failure"] += 1
    return {
        "unavailable_attempts": dict(availability),
        "exception_attempts": dict(exceptions),
        "semantic_methods": dict(methods),
        "semantic_measurement_errors": dict(invalid),
        "semantic_measurement_usable": not invalid and not exceptions["membership"] and not exceptions["matrix"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--sealed", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report, receipt = runner.replay(args.artifact, args.sealed)
    cases = frozen.load(report["split"], args.sealed if report["split"] == "heldout" else None)
    results = [inspect(cases, trial) for trial in report["trials"]]
    data = {"artifact_sha256": receipt, "audit_sha256": runner.code_digest(["audit.py"]), "trials": results}
    print("Postflight SHA-256", runner.save(args.out, data))
    if not all(item["semantic_measurement_usable"] for item in results):
        raise SystemExit("Semantic measurement unavailable or malformed. Withhold performance claims.")


if __name__ == "__main__":
    main()
