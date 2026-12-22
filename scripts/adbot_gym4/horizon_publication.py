"""Release numerical results without disclosing the retired panel, task aliases or receipts.

This tool accepts only a frozen pair replayed on the host. It does not run the
application, score text or change any acceptance criterion.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from . import frozen, runner
from .horizon_assessment import protocol, report, trial
from .horizon_assessment.transport import require

# No untrusted job status, evidence text, route, source identifier, credential
# or exception string can be selected as a measurement.
RATES = (
    "all_gates",
    "verified_completion",
    "withholding",
    "answer_audit",
    "false_per_signal",
    "false_per_attempt",
)
COUNTS = (
    "submitted_prose_accuracy",
    "requested_fact_coverage",
    "citation_precision",
    "unsupported_references",
    "missing_references",
    "field_accuracy",
    "record_coverage",
    "duplicate_fraction",
    "draft_coverage",
    "approval_wait_fraction",
    "simulated_operator_reviews",
    "recovery_scheduled",
    "recovery_triggered",
    "provider_recovery_scheduled",
)
CLASSES = ("primary", "controls", "prerequisites")


def fingerprint(value):
    return frozen.digest(frozen.canonical(value) + b"\n")


def cohort(rows, *, full=False):
    result = report.summary(rows)
    missing = Counter()
    for row in rows:
        reason = row.get("unavailable")
        if reason:
            bucket = "admission_refusal" if reason.startswith("admission_") else "other_unavailable"
            missing[reason if reason in {"admission_422", "admission_503"} else bucket] += 1
    data = {
        "attempts": len(rows),
        "admitted": result["admitted"],
        "unavailable": dict(missing),
        "measured_scope_violations": sum(result["scope_violations"].values()),
        **{key: result[key] for key in RATES},
    }
    if full:
        data.update({key: result[key] for key in COUNTS})
        # Includes adverse injections. A retained checkpoint is not proof
        # that the resumed task has met its original objective.
        data["observed_recovery_events"] = {
            flag: sum(row.get("recovery", {}).get(flag) is True for row in rows)
            for flag in ("interrupted", "resumed", "branches", "provider_fault", "provider_schedule")
        }
        data["resources"] = result["resources"]
        data["adequate_only_resources"] = result["resources_adequate_only"]
    return data


def mechanism(rows):
    fields = ("candidates", "approved", "approval_requests", "dispatched", "selected", "reused", "parallel", "inline")
    operations = Counter()
    for item in rows:
        mechanism = item.get("mechanism", {})
        for key in fields:
            operations[key] += int(mechanism.get(key, 0))
    return {
        **cohort(rows),
        "observed": dict(operations),
        "operator_ms": report.timing([r.get("mechanism", {}) for r in rows], "review_ms", 1000),
        "resources": report.resources(rows),
    }


def split(rows):
    return {
        "primary": [r for r in rows if r["primary"]],
        "controls": [r for r in rows if not r["primary"]],
        "prerequisites": [r["prior"] for r in rows if r.get("prior")],
    }


def family(rows):
    # Each family contributes exactly one adequately supported and one
    # adverse case. No per-case source, model request or answer is included.
    require(len(rows) == 2 and sum(r["positive"] for r in rows) == 1, "Unpaired objective")
    return {
        "admitted": sum(r.get("status") is not None for r in rows),
        "verified_completion": sum(r["positive"] and r["passed"] for r in rows),
        "correct_withholding": sum(not r["positive"] and r["passed"] for r in rows),
        "answer_audit": sum(r["answer"] for r in rows),
        "false_successes": sum(r["false_success"] for r in rows),
        "signals": sum(r["signal"] for r in rows),
    }


def arm(card):
    rows = card["rows"]
    groups = split(rows)
    require(len(groups["primary"]) == 24 and len(groups["controls"]) == 4, "Wrong cohort size")
    primary = groups["primary"]
    checks = {
        "manifest_sha256": card["manifest"],
        "seal_sha256": card["seal"],
        "score_sha256": fingerprint(card),
        "build": {
            name: card["build"][name]
            for name in ("revision", "app_tree", "image", "libraries", "asset", "limits", "worker")
        },
    }
    return {
        **checks,
        **{name: cohort(groups[name], full=True) for name in CLASSES},
        "all_job_resources": card["scores"]["all_job_resources"],
        "family_pairs": {str(n): family([r for r in primary if r["family"] == n]) for n in range(1, 13)},
        "provider": {
            label: cohort([r for r in primary if (r["provider"] == "off") == off], full=True)
            for label, off in [("disabled", True), ("simulated", False)]
        },
        "interventions": {
            profile: {
                label: mechanism([r for r in rows if r["primary"] == active and r["family"] == n])
                for label, active in [("requested", True), ("matched_control", False)]
            }
            for profile, n in [("field_reuse", 11), ("parallel_review", 12)]
        },
    }


def matched(left, right):
    require([r["id"] for r in left] == [r["id"] for r in right], "Unpaired data")
    pairs = [
        (a, b) for a, b in zip(left, right, strict=True) if a.get("status") is not None and b.get("status") is not None
    ]
    common = [[pair[i] for pair in pairs] for i in [0, 1]]
    return {
        "attempts": len(left),
        "both_admitted": len(common[0]),
        "all_pairs": report.contrast(left, right)["transitions"],
        "common_transitions": report.contrast(*common)["transitions"],
        "historical_among_both_admitted": cohort(common[0], full=True),
        "candidate_among_both_admitted": cohort(common[1], full=True),
    }


def publish(materials, historical, candidate, seals):
    # The locked comparison verifies both submissions, the full chain of
    # receipts and the shared environment before this public reduction.
    require(
        tuple(frozen.digest((folder / "sealed.json").read_bytes()) for folder in (historical, candidate))
        == tuple(seals),
        "Unrecognized external receipt seal",
    )
    comparison = trial.compare(materials, historical, candidate)
    before, after = (trial.replay(materials, folder) for folder in (historical, candidate))
    require(
        (comparison["baseline"], comparison["candidate"]) == (before["seal"], after["seal"]) == tuple(seals),
        "Arm changed",
    )
    left, right = (split(card["rows"]) for card in (before, after))
    return {
        "profile": protocol.PROFILE,
        "code_lock_sha256": protocol.check_lock(),
        "comparison_sha256": fingerprint(comparison),
        "historical": arm(before),
        "candidate": arm(after),
        "matched": {name: matched(left[name], right[name]) for name in ("primary", "controls")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("materials", "historical", "candidate", "out"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--seals", required=True, nargs=2, metavar=("HISTORICAL", "CANDIDATE"))
    args = parser.parse_args()
    print(
        "Publication SHA-256",
        runner.save(args.out, publish(args.materials, args.historical, args.candidate, args.seals)),
    )


if __name__ == "__main__":
    main()
