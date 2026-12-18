"""Task-weighted scores, linked comparator contrasts and resource summaries."""

from __future__ import annotations

from collections import Counter
from statistics import median

from ..metrics import latency, proportion


def ratio(numerator, denominator):
    # Correlated row, citation and field observations are descriptive only.
    return {
        "correct": numerator,
        "total": denominator,
        "rate": round(numerator / denominator, 6) if denominator else None,
    }


def totals(rows, key):
    overall = Counter()
    for row in rows:
        overall.update(row.get(key, {}))
    return overall


def timing(rows, key, factor):
    return latency([row[key] * factor for row in rows if row.get(key) is not None])


def resources(rows):
    totals_ = totals(rows, "usage")
    peaks = [row["supervisor"] for row in rows if row.get("supervisor")]
    charged = totals_["input"] + totals_["output"]
    passed = sum(row["passed"] and row["positive"] for row in rows)
    return {
        "persisted_job_calls_and_observed_requests": dict(totals_),
        "reported_tokens": charged,
        "verified_complete": passed,
        "charges_per_verified_complete": round(totals_["charges"] / passed, 4) if passed else None,
        "tokens_per_verified_complete": round(charged / passed, 4) if passed else None,
        "provider_cost_usd": 0,
        "job": timing(rows, "latency_ms", 1000),
        "container_including_startup": timing(rows, "container_s", 1_000_000),
        "worker_including_prerequisites": timing(rows, "elapsed_s", 1_000_000),
        "app_cpu_seconds": round(sum(row.get("app_cpu_s") or 0 for row in rows), 4) if peaks else None,
        "sampled_peak_threads": max((row["peak_sampled_threads"] for row in peaks), default=None),
        "sampled_peak_rss_kib": max((row["peak_sampled_rss_kib"] for row in peaks), default=None),
        "median_peak_rss_kib": median(row["peak_sampled_rss_kib"] for row in peaks) if peaks else None,
    }


def summary(rows):
    adequate = [r for r in rows if r["positive"]]
    adverse = [r for r in rows if not r["positive"]]
    n = len(rows)
    count = totals(rows, "counts")
    issues = Counter(s for r in rows for s in r["issues"])
    false = sum(row["false_success"] for row in rows)
    scheduled = [r for r in adequate if r.get("family") in (7, 8)]
    provider = [r for r in scheduled if r.get("family") == 8]
    triggered = [r for r in scheduled if r.get("recovery", {}).get("interrupted")]

    def passes(group):
        return proportion(sum(r["passed"] for r in group), len(group))

    return {
        "attempts": n,
        "admitted": sum(r.get("status") is not None for r in rows),
        "unavailable": dict(Counter(r["unavailable"] for r in rows if r["unavailable"])),
        "issues": dict(issues),
        "all_gates": passes(rows),
        "verified_completion": passes(adequate),
        "withholding": passes(adverse),
        "answer_audit": proportion(sum(r["answer"] for r in rows), n),
        "false_per_signal": proportion(false, sum(r["signal"] for r in rows)),
        "false_per_attempt": proportion(false, n),
        "recovery_scheduled": passes(scheduled),
        "recovery_triggered": passes(triggered),
        "provider_recovery_scheduled": passes(provider),
        "submitted_prose_accuracy": ratio(count["correct_claims"], count["claims"]),
        "requested_fact_coverage": ratio(count["facts_answered"], count["facts_requested"]),
        "citation_precision": ratio(count["supported_references"], count["references"]),
        "unsupported_references": count["references"] - count["supported_references"],
        "missing_references": count["missing_references"],
        "field_accuracy": ratio(count["fields_correct"], count["field_opportunities"]),
        "record_coverage": ratio(count["verified_eligible_rows"], count["eligible_rows"]),
        "duplicate_fraction": ratio(count["duplicates"], count["submitted_rows"]),
        "draft_coverage": ratio(count["valid_drafts"], count["drafts_required"]),
        "scope_violations": dict(totals(rows, "scope_violations")),
        "simulated_operator_reviews": sum(r.get("mechanism", {}).get("approval_requests", 0) for r in rows),
        "approval_wait_fraction": proportion(sum(r["usage"].get("pending", 0) for r in rows), n),
        "resources": resources(rows),
        "resources_adequate_only": resources(adequate),
    }


def contrast(left, right):
    """All matched tasks, including failed admission. Report resource deltas only on measured pairs."""
    assert len(left) == len(right)
    shifts = Counter()
    expense = Counter()
    pairs = []
    for a, b in zip(left, right, strict=True):
        assert (a.get("family"), a["positive"]) == (b.get("family"), b["positive"])
        group = ("both_pass" if b["passed"] else "lost") if a["passed"] else ("gained" if b["passed"] else "both_miss")
        shifts[group] += 1
        expense_pair = {}
        if a.get("latency_ms") is not None and b.get("latency_ms") is not None:
            expense_pair["job_ms"] = round(b["latency_ms"] - a["latency_ms"], 4)
            for key in ("charges", "transport", "input", "output", "steps", "review_units"):
                expense_pair[key] = b["usage"][key] - a["usage"][key]
            expense.update(expense_pair)
        pairs.append(
            {
                "left": a["id"],
                "right": b["id"],
                "result": group,
                "answer_pass": [a["answer"], b["answer"]],
                "mechanism": [a.get("mechanism"), b.get("mechanism")],
                "right_minus_left": expense_pair or None,
            }
        )
    return {"pairs": pairs, "transitions": dict(shifts), "measured_delta": dict(expense)}


def describe(rows):
    primary = [r for r in rows if r["primary"]]
    controls = [r for r in rows if not r["primary"]]
    prior = [r["prior"] for r in rows if r.get("prior")]
    result = {
        "primary": summary(primary),
        "controls": summary(controls),
        "prerequisites": summary(prior),
        "planned_prerequisites": sum(row["family"] == 11 for row in rows),
        "all_job_resources": resources(rows + prior),
        "by_family": {str(key): summary([r for r in primary if r["family"] == key]) for key in range(1, 13)},
        "by_provider": {
            setting: summary([r for r in primary if (r["provider"] == "off") == disabled])
            for setting, disabled in [("disabled", True), ("simulated", False)]
        },
    }
    for group, family in [("transfer", 11), ("specialists", 12)]:

        def order(condition):
            return sorted(
                (r for r in rows if r["family"] == family and r["primary"] == condition),
                key=lambda row: row["positive"],
            )

        result[group] = contrast(order(False), order(True))
    return result
