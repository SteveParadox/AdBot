"""Strict offline reducer for the preregistered recovery worker panels."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median


def require(predicate, message):
    if not predicate:
        raise ValueError(message)


def interval(success, n):
    """Descriptive attempt-level Wilson interval. Within-subject repeats are correlated."""
    z = 1.959963984540054
    center = (success + z*z/2) / (n + z*z)
    margin = z * sqrt((success * (n-success) / n + z*z/4)) / (n + z*z)
    return [round(max(0, center-margin), 4), round(min(1, center+margin), 4)]


def stats(rows):
    n = len(rows)
    require(n, "Missing comparator")
    success = sum(r["verified"] for r in rows)
    times = sorted(r["elapsed_ms"] for r in rows)
    totals = {key: sum(r[key] for r in rows) for key in (
        "admitted", "input_estimate", "output_estimate", "input_bytes", "steps", "reads", "loads", "unauthorized")}
    return {
        "attempts": n, "distinct_objectives": len({(r["subject"], r["field"]) for r in rows}),
        "verified": success, "rate": round(success/n, 4), "attempt_wilson_95": interval(success, n),
        "supported": sum(r["supported"] for r in rows), "false_success": sum(r["false_success"] for r in rows),
        "dispatches": sum(r["origins"].count("reviewed_render_skill") for r in rows),
        "unavailable_review": sum(r.get("activation") == "unavailable" for r in rows),
        "denials_by_purpose": dict(Counter(c for r in rows for c in r.get("denials", ()))),
        **totals, "calls_by_purpose": dict(Counter(c for r in rows for c in r["calls"])),
        "admissions_per_verified": round(totals["admitted"]/success, 3) if success else None,
        "estimated_tokens_per_verified": round((totals["input_estimate"] + totals["output_estimate"])/success, 3)
        if success else None,
        "median_ms": round(median(times), 2), "p95_ms": round(times[ceil(0.95*n)-1], 2),
        "cpu_ms": round(sum(r["cpu_ms"] for r in rows), 3),
    }


def _key(r):
    return (r["cohort"], r["subject"], r["field"], r.get("condition", r["case"]), r.get("step_cap", 2),
            r["allowance"], r["phase"], r["policy"], r["memory"], r.get("token_cap"))


def validate(rows):
    require(len({_key(r) for r in rows}) == len(rows), "Duplicated trial")
    for row in rows:
        require(all(type(row[k]) is bool for k in ("verified", "supported", "false_success", "memory")),
                "Non-Boolean verdict")
        require(row["terminal"] in {"completed", "failed", "cancelled"}
                and (row["verified"] or row["false_success"]) == (row["terminal"] == "completed")
                and not (row["verified"] and row["false_success"])
                and (not row["verified"] or row["supported"] and row["calls"].count("verify") == 1
                     and row["case"] not in {"bad_citation", "stalled"} and row["steps"] >= 2
                     and row["actions"][-1:] == ["COMPLETE"]),
                "Inconsistent publication grade")
        require(len(row["calls"]) == row["admitted"] <= row["allowance"]
                and len(row["origins"]) == len(row["actions"]) == row["steps"] <= row.get("step_cap", 2),
                "Missing actions or budget mismatch")
        require(all(type(row[k]) is int and row[k] >= 0 for k in (
            "reads", "loads", "admitted", "unauthorized", "input_bytes", "input_estimate", "output_estimate")),
            "Invalid counters")
        require(row["origins"].count("reviewed_render_skill") <= 1, "Duplicate dispatch")
        if "token_cap" in row:
            require(row["input_estimate"] + row["output_estimate"] <= row["token_cap"], "Exceeded token budget")
        if "reviewed_render_skill" in row["origins"]:
            require(row["phase"] == "approved" and row["memory"] and row["origins"][0] == "reviewed_render_skill"
                    and row.get("activation", "active") == "active" and row["actions"][0] == "OBSERVE",
                    "Ineligible reviewed operation")
            if "token_cap" in row:
                require(row["trigger"] == "tokens" and row["denials"][0] == "decide" and "decide" not in row["calls"],
                        "Token fallback was not strictly pre-admission")


def _load(path, panel_hash):
    data = path.read_bytes()
    head, *rows, cost = map(json.loads, data.splitlines())
    require(head["panel_sha256"] == panel_hash and head["environment"]["models"] == "simulated"
            and head["environment"]["real_calls"] == head["environment"]["paid_calls"] == 0,
            "Unexpected environment or panel")
    require(cost["elapsed_ms"] > 0 and cost["peak_rss_os_units"] > 0, "Missing process accounting")
    validate(rows)
    return head, rows, {"sha256": sha256(data).hexdigest(), **head, **cost, "overall": stats(rows)}


def _transfer(rows, panel, *, full):
    out = {}
    teachers = [r for r in rows if r["phase"].startswith("teacher-")]
    expected_teachers = {(i, f"teacher-{j}", t["subject"], t["field"]) for i, group in enumerate(panel)
                         for j, t in enumerate(group["teachers"])}
    expected = {(i, item["subject"], item["field"], case, 2, calls)
                for i, group in enumerate(panel) for item in group["targets"]
                for case, calls in [("fresh", 12), ("fresh", 2)] + ([("redirect", 12)] if group["control"] == "link" else [])}
    require({(r["cohort"], r["phase"], r["subject"], r["field"]) for r in teachers} == expected_teachers
            and len(teachers) == len(expected_teachers), "Missing teachers")
    out["teachers"] = stats(teachers)
    conditions = [("candidate", p) for p in ("worker", "direct", "broad")]
    if full:
        conditions.append(("approved", "worker"))
    n = len(teachers)
    for phase, policy in conditions:
        subset = [r for r in rows if (r["phase"], r["policy"]) == (phase, policy)
                  and r["memory"] and r["case"] in {"fresh", "redirect"}]
        require({_key(r)[:6] for r in subset} == expected, "Missing transfer trial")
        n += len(subset)
        label = f"{phase}_{policy}"
        out[label] = stats(subset)
        out[label + "_tight"] = stats([r for r in subset if r["allowance"] == 2])
        out[label + "_ordinary"] = stats([r for r in subset if r["allowance"] == 12])
    if full:
        for key in ("retired", "disabled", "changed", "bad_citation", "stalled"):
            subset = [r for r in rows if ("disabled" if not r["memory"] else "retired" if r["phase"] == "retired"
                      else r["case"]) == key]
            require(len(subset) == sum(len(g["targets"]) for g in panel), "Missing control")
            n += len(subset)
            out[key] = stats(subset)
    require(len(rows) == n, "Unassigned transfer trials")
    return out


def _contrast(rows, mode):
    out = {}
    limits = [(2, 2), (3, 3), (20, 12)] if mode == "capacity" else [(2, 12), (3, 12)]
    require(len(rows) == 4 + 18 * len(limits), "Unexpected paired trial count")
    for cap, calls in limits:
        block = [r for r in rows if r["phase"] != "teacher" and (r["step_cap"], r["allowance"]) == (cap, calls)]
        arm = {}
        for phase, policy in (("candidate", "worker"), ("candidate", "broad"), ("approved", "worker")):
            selected = [r for r in block if (r["phase"], r["policy"]) == (phase, policy)]
            matched = [r for r in selected if r["condition"] in {"automatic", "linked"}]
            require(len(matched) == 4 and len({r["subject"] for r in matched}) == 2, "Missing pair")
            for subject in {r["subject"] for r in matched}:
                pair = [r for r in matched if r["subject"] == subject]
                require({r["condition"] for r in pair} == {"automatic", "linked"}
                        and len({r["initial"] for r in pair}) == 1, "Different visible inputs")
            label = f"{phase}_{policy}"
            arm[label] = stats(matched)
            if policy == "worker":
                controls = [r for r in selected if r not in matched]
                require({r["condition"] for r in controls} == {"missing", "drift", "changed"}, "Missing drift controls")
                arm[label + "_controls"] = {r["condition"]: {k: r[k] for k in (
                    "actions", "origins", "verified", "false_success", "admitted", "loads")} for r in controls}
        out[f"{cap}_steps_{calls}_calls"] = arm
    return out


def _tokens(rows, panel):
    out = {}
    teachers = [r for r in rows if r["phase"].startswith("teacher-")]
    count = sum(len(g["targets"]) for g in panel)
    require(len(teachers) == sum(len(g["teachers"]) for g in panel) and len(rows) == len(teachers) + 11 * count,
            "Missing token trials")
    out["teachers"] = stats(teachers)
    for cap in (2000, 3000, 12000):
        arm = {}
        for phase, memory in (("candidate", True), ("approved", True), ("approved", False)):
            selected = [r for r in rows if r["phase"] == phase and r["memory"] == memory
                        and r.get("token_cap") == cap and r["case"] == "fresh"]
            require(len(selected) == count, "Missing token comparator")
            arm[phase if memory else "memory_disabled"] = stats(selected)
        out[f"{cap}_tokens"] = arm
    for case in ("bad_citation", "stalled"):
        selected = [r for r in rows if r["case"] == case and r.get("token_cap") == 2000]
        require(len(selected) == count, "Missing token control")
        out[case] = stats(selected)
    return out


def summarize(panel, paths):
    raw = panel.read_bytes()
    data = json.loads(raw)
    reports = {}
    for path in paths:
        head, rows, metadata = _load(path, sha256(raw).hexdigest())
        mode = head["mode"]
        require(mode in {"baseline", "full", "contrast", "capacity", "tokens"}, "Unknown trial family")
        if mode in {"contrast", "capacity"}:
            detail = _contrast(rows, mode)
        elif mode == "tokens":
            detail = _tokens(rows, data)
        else:
            detail = _transfer(rows, data, full=mode == "full")
        require(path.name not in reports, "Duplicated run label")
        reports[path.name] = {**metadata, "groups": detail}
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("results", type=Path, nargs="+")
    args = parser.parse_args()
    report = summarize(args.panel, args.results)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n")

