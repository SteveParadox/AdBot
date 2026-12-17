"""Pair exactly the common public specialist transitions and retain missing and failed checks."""

import argparse
from collections import Counter
from pathlib import Path

from . import frozen, grade, metrics, reviews, runner


def common(data):
    return {
        row["fault"]: (row, pair)
        for row, pair in zip(data["score"]["transitions"], data["raw"]["worker"]["attempts"], strict=True)
        if row["fault"] in reviews.DEFAULT
    }


def verification(row):
    if "error" in row:
        return {"error": row["error"], "revoked": row.get("mode") == "pending" and row.get("retained_vetoes", 0) > 0}
    return {k: row[k] for k in ["claims", "met", "vetoes", "retained_vetoes"]}


def compare(inline, parallel):
    if (
        inline["parallel"] is not False
        or parallel["parallel"] is not True
        or not grade.exact(inline["build"], parallel["build"])
    ):
        raise ValueError("Pair opposite settings on the same build")
    arms = [common(r) for r in (inline, parallel)]
    if any(list(arm) != reviews.DEFAULT for arm in arms):
        raise ValueError("Mismatched specialist schedule")
    different, outcomes, summary = [], [], {}
    for mode, arm in zip(("inline", "parallel"), arms, strict=True):
        successful, rejected, absent = [], [], []
        completed = Counter()
        for fault, (row, pair) in arm.items():
            for label in ("passed", "available", "facts", "state"):
                completed[label] += int(row[label])
            if fault in reviews.BLOCK:
                completed["blocked_controls"] += 1
                completed["revoked"] += int(row["revoked"] is True)
            for attempt, review in enumerate(pair):
                bucket = rejected if fault in reviews.BLOCK and attempt == 1 else successful
                if "elapsed_us" in review:
                    bucket.append(review["elapsed_us"])
                else:
                    absent.append([fault, attempt])
        summary[mode] = {
            "transitions": len(arm),
            "counts": dict(completed),
            "scheduled_verification": metrics.latency(successful),
            "scheduled_rejection": metrics.latency(rejected),
            "missing_timings": absent,
        }
    for fault in reviews.DEFAULT:
        (a, one), (b, two) = [arm[fault] for arm in arms]
        if a["passed"] != b["passed"]:
            outcomes.append({"fault": fault, "benefits": "inline" if a["passed"] else "parallel"})
        for position, (x, y) in enumerate(zip(one, two, strict=True)):
            if not grade.exact(verification(x), verification(y)):
                different.append([fault, position])
    return {
        "revision": inline["build"]["revision"],
        "matched": summary,
        "changed_dispositions": different,
        "changed_passes": outcomes,
        "additional_delegated": [r for r in parallel["score"]["transitions"] if r["fault"] not in reviews.DEFAULT],
    }


def report(inline_path, parallel_path):
    receipts = [inline_path, parallel_path]
    return {
        "profile": "specialists_matched_v1",
        "code": runner.code_digest(["review_comparison.py", "reviews.py"]),
        "receipts": [frozen.digest(p.read_bytes()) for p in receipts],
        **compare(*(reviews.replay(p) for p in receipts)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inline", type=Path)
    parser.add_argument("parallel", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print("Matched comparison SHA-256", runner.save(args.out, report(args.inline, args.parallel)))


if __name__ == "__main__":
    main()
