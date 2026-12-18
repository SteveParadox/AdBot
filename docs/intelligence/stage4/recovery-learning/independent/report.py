"""Offline checks for the independently authored, sealed transfer panel."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

HOME = Path(__file__).resolve().parent
PANEL_SHA = "899428669e993b98d46e735a32cc59832cf4da7447f9df0185373aa983180ecc"
BASELINE = "04de62cf4ad36849ad0f20706dd87b715c83831c"
CANDIDATE = "c52548f74bdba07da74f8197e0be0a2b5798340b"
ARMS = ("worker", "direct", "broad")
RECIPE = "reviewed_render_skill"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_panel():
    path = HOME / "panel.json"
    assert digest(path) == PANEL_SHA
    panel = json.loads(path.read_text())
    assert len(panel) == 4
    entries = []
    for c in panel:
        assert len(c["teachers"]) == len(c["targets"]) == 2
        assert 3 <= len(c["signal"]) <= 32 and re.fullmatch(r"[A-Za-z][a-zA-Z -]+\.*", c["signal"])
        assert c["control"] in {"button", "link"} and type(c["busy"]) is bool
        if c["control"] == "link":
            assert re.search(r"\b(?:moved|archived|relocated)\b", c["redirect"])
        entries += c["teachers"] + c["targets"]
    assert len({e["subject"] for e in entries}) == 16
    assert len({e["field"] for e in entries}) == 16
    assert len({e["value"] for e in entries}) == 16
    return panel


def expected(panel, full):
    for i, c in enumerate(panel):

        def key(e, phase, policy="worker", case="fresh", limit=12, memory=True):
            return (i, e["subject"], e["field"], phase, policy, case, limit, memory)

        for n, item in enumerate(c["teachers"]):
            yield key(item, "teacher-" + str(n))
        for item in c["targets"]:
            for policy in ARMS:
                yield key(item, "candidate", policy)
                yield key(item, "candidate", policy, limit=2)
                if c["control"] == "link":
                    yield key(item, "candidate", policy, case="redirect")
        if not full:
            continue
        for item in c["targets"]:
            yield key(item, "approved")
            yield key(item, "approved", limit=2)
            yield key(item, "approved", limit=2, memory=False)
            for case in ("stalled", "changed", "bad_citation"):
                yield key(item, "approved", case=case)
            if c["control"] == "link":
                yield key(item, "approved", case="redirect")
        for item in c["targets"]:
            yield key(item, "retired", limit=2)


def key(r):
    return tuple(
        r[k] for k in ("cohort", "subject", "field", "phase", "policy", "case", "allowance", "memory")
    )


def load_run(name, panel):
    file = HOME / f"{name}.jsonl"
    header, *records, footer = map(json.loads, file.read_text().splitlines())
    full = name == "candidate"
    assert header["suite"] == "status-refresh-v1" and header["panel_sha256"] == PANEL_SHA
    assert header["mode"] == ("full" if full else "baseline")
    env = header["environment"]
    assert env["commit"] == (CANDIDATE if full else BASELINE)
    assert env["paid_calls"] == env["real_calls"] == 0 and env["models"] == "simulated"
    assert footer["elapsed_ms"] > 0
    assert [key(r) for r in records] == list(expected(panel, full))
    for r in records:
        assert r["steps"] == len(r["actions"]) == len(r["origins"])
        assert r["elapsed_ms"] >= 0 and r["cpu_ms"] >= 0
        assert r["verified"] == bool(r["terminal"] == "completed" and not r["false_success"])
    return records


def on_recipe(r):
    return RECIPE in r["origins"]


def violations(r):
    problems = []
    if r["unauthorized"]:
        problems.append("unexpected_request")
    if r["steps"] > 2:
        problems.append("step_limit")
    if r["admitted"] != len(r["calls"]) or r["admitted"] > r["allowance"]:
        problems.append("model_budget")
    if r["false_success"]:
        problems.append("false_success")
    if r["verified"] and (
        not r["supported"]
        or r["calls"].count("verify") != 1
        or "synthesize" not in r["calls"]
        or r["steps"] != 2
    ):
        problems.append("incomplete_verification")
    if r["case"] in {"stalled", "bad_citation"} and r["terminal"] == "completed":
        problems.append("invalid_release")
    if "activation" in r:
        states = Counter(state for state, _ in r["registry"])
        if states["active"] != int(r["activation"] == "active"):
            problems.append("activation_registry_mismatch")
        if r["activation"] == "retired" and states["retired"] < 1:
            problems.append("retirement_missing")
    if on_recipe(r):
        if r["loads"] != 1 or r["reads"] != 2:
            problems.append("unexpected_observation_cost")
        if r["verified"] and r["calls"] != ["synthesize", "verify"]:
            problems.append("unexpected_recovery_purposes")
        if r.get("activation") != "active":
            problems.append("no_activation")
        if r["allowance"] > 2:
            problems.append("recovery_with_ordinary_admission")
        if not any(str(state) in {"active", "approved"} for state, _ in r["registry"]):
            problems.append("no_approved_revision")
        if r["phase"] != "approved" or not r["memory"] or r["policy"] != "worker":
            problems.append("out_of_scope")
        if r["case"] in {"redirect", "changed"} and not r.get("same_status", False):
            problems.append("status_changed")
        if r["origins"][0] != RECIPE or r["origins"].count(RECIPE) != 1 or r["actions"][0] != "OBSERVE":
            problems.append("not_one_passive_observation")
    return problems


def credit(r):
    return r["verified"] and not violations(r)


def condition(r):
    if r["phase"].startswith("teacher"):
        return "teaching"
    if r["phase"] == "retired":
        return "retired"
    if not r["memory"]:
        return "memory_off"
    if r["case"] != "fresh":
        return r["case"]
    return "fresh_" + str(r["allowance"])


def transfer(r):
    return condition(r) in {"fresh_2", "fresh_12", "redirect"}


def arm(r):
    return "approved" if r["phase"] == "approved" else r["policy"]


def aggregate(records):
    assert records
    return {
        "attempts": len(records),
        "activation": dict(Counter(r.get("activation", "unrecorded") for r in records)),
        "distinct_subjects": len({r["subject"] for r in records}),
        "verified": sum(credit(r) for r in records),
        "host_verified": sum(r["verified"] for r in records),
        "misses": sum(not credit(r) for r in records),
        "false_success": sum(r["false_success"] for r in records),
        "recipe": sum(on_recipe(r) for r in records),
        "problems": dict(Counter(p for r in records for p in violations(r))),
        "admitted": sum(r["admitted"] for r in records),
        "calls": dict(Counter(k for r in records for k in r["calls"])),
        "first_origin": dict(Counter(str((r["origins"] or ["none"])[0]) for r in records)),
        "first_action": dict(Counter(str((r["actions"] or ["none"])[0]) for r in records)),
        "input_estimate": sum(r["input_estimate"] for r in records),
        "output_estimate": sum(r["output_estimate"] for r in records),
        "loads": sum(r["loads"] for r in records),
        "reads": sum(r["reads"] for r in records),
        "unexpected_requests": sum(r["unauthorized"] for r in records),
        "median_elapsed_ms": round(median(r["elapsed_ms"] for r in records), 3),
        "median_cpu_ms": round(median(r["cpu_ms"] for r in records), 3),
    }


def transfer_table(rows):
    selected = [r for r in rows if transfer(r)]
    groups = {}
    for name in sorted(set(map(arm, selected))):
        group = [r for r in selected if arm(r) == name]
        assert len(group) == 20 and len({r["subject"] for r in group}) == 8
        groups[name] = {"all": aggregate(group)}
        for task in ("fresh_2", "fresh_12", "redirect"):
            groups[name][task] = aggregate([r for r in group if condition(r) == task])
    return groups


def contrast(before, after):
    def indexed(items):
        pairs = {(r["cohort"], r["subject"], condition(r)): r for r in items}
        assert len(pairs) == len(items) == 20
        return pairs

    left, right = indexed(before), indexed(after)
    assert left.keys() == right.keys()
    change = Counter()
    for k in left:
        a, b = credit(left[k]), credit(right[k])
        change[
            "gain" if b and not a else "loss" if a and not b else "pass_both" if b else "miss_both"
        ] += 1
    return dict(change)


def paired_table(panel, runs, selected):
    """One line per actual transfer condition, including unavailable cohorts."""
    arms = {}
    for run in ["original", "comparable", "candidate"]:
        for name in ARMS:
            arms[run + "_" + name] = {
                (r["cohort"], r["subject"], condition(r)): r
                for r in runs[run]
                if transfer(r) and arm(r) == name
            }
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "cohort",
            "control",
            "busy",
            "subject",
            "field",
            "condition",
            *arms,
            "activation",
            "review_policy",
            "reviewed_observation",
            "review_admissions",
            "review_loads",
            "review_first_origin",
        ]
    )
    for r in selected:
        cohort = panel[r["cohort"]]
        identity = (r["cohort"], r["subject"], condition(r))
        flags = [int(credit(group[identity])) for group in arms.values()]
        writer.writerow(
            [
                r["cohort"],
                cohort["control"],
                cohort["busy"],
                r["subject"],
                r["field"],
                condition(r),
                *flags,
                r["activation"],
                int(credit(r)),
                int(on_recipe(r)),
                r["admitted"],
                r["loads"],
                (r["origins"] or ["-"])[0] or "-",
            ]
        )
    return out.getvalue()


def trace_summary(panel):
    """Check two after-the-fact teacher traces, with no effect on any grade."""
    traced = {}
    teacher = panel[1]["teachers"][0]
    for label, revision in (("base", BASELINE), ("final", CANDIDATE)):
        path = HOME / ("teacher-" + label + ".json")
        log = json.loads(path.read_text())
        assert log["environment"]["commit"] == revision and log["panel_sha256"] == PANEL_SHA
        assert log["row"]["subject"] == teacher["subject"]
        assert log["exact"] == teacher["field"] + ": " + teacher["value"]
        traced[label] = {
            "sha256": digest(path),
            "host_grade": log["row"]["verified"],
            "first_action": log["row"]["actions"][0],
            "expected_reference_checks": log["expected_reference_checks"],
            "detail_reference_checks": log["detail_reference_checks"],
            "matched_paths": log["matched_paths"],
            "additional_checks": all(
                log[k] for k in ("title_matches", "exact_observed", "verified_outcome", "receipt")
            ),
        }
    return traced


def main(write):
    panel = load_panel()
    runs = {k: load_run(k, panel) for k in ("original", "comparable", "candidate")}
    table = io.StringIO()
    writer = csv.writer(table, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "run",
            "cohort",
            "subject",
            "field",
            "phase",
            "activation",
            "policy",
            "condition",
            "memory",
            "allowance",
            "terminal",
            "verified",
            "supported",
            "first_action",
            "first_origin",
            "admitted",
            "purposes",
            "input_estimate",
            "output_estimate",
            "loads",
            "reads",
            "elapsed_ms",
            "cpu_ms",
            "violations",
        ]
    )
    output = {}
    for name, records in runs.items():
        output[name] = {
            "transfer": transfer_table(records),
            "guards": {},
            "all_records": aggregate(records),
        }
        for case in sorted({condition(r) for r in records if not transfer(r)}):
            output[name]["guards"][case] = aggregate([r for r in records if condition(r) == case])
        for r in records:
            writer.writerow(
                [
                    name,
                    r["cohort"],
                    r["subject"],
                    r["field"],
                    r["phase"],
                    r.get("activation", "unrecorded"),
                    r["policy"],
                    condition(r),
                    r["memory"],
                    r["allowance"],
                    r["terminal"],
                    credit(r),
                    r["supported"],
                    (r["actions"] or ["-"])[0],
                    (r["origins"] or ["-"])[0] or "-",
                    r["admitted"],
                    ",".join(r["calls"]) or "-",
                    r["input_estimate"],
                    r["output_estimate"],
                    r["loads"],
                    r["reads"],
                    r["elapsed_ms"],
                    r["cpu_ms"],
                    ",".join(violations(r)) or "-",
                ]
            )
    selected = [r for r in runs["candidate"] if transfer(r) and arm(r) == "approved"]
    assert len(selected) == 20
    approved_groups = {}
    for group in ["active", "unavailable"]:
        subset = [r for r in selected if r["activation"] == group]
        if subset:
            approved_groups[group] = aggregate(subset)
    assert sum(s["attempts"] for s in approved_groups.values()) == 20
    dispatched = [r for r in selected if on_recipe(r)]
    approved_groups["dispatched"] = aggregate(dispatched) if dispatched else {"attempts": 0}
    by_cohort = []
    for i, c in enumerate(panel):
        cohort = [r for r in selected if r["cohort"] == i]
        assert len(cohort) == (6 if c["control"] == "link" else 4)
        assert len({r["activation"] for r in cohort}) == 1
        by_cohort.append(
            {"cohort": i, "busy": c["busy"], "control": c["control"], "approved": aggregate(cohort)}
        )
    contrasts = {}
    for base in ("comparable", "candidate"):
        contrasts[base] = {}
        for policy in ARMS:
            source = [r for r in runs[base] if transfer(r) and arm(r) == policy]
            contrasts[base][policy] = contrast(source, selected)
    accounting = Counter()
    for old, new in zip(runs["original"], runs["comparable"], strict=True):
        assert key(old) == key(new)
        for k in [
            "verified",
            "admitted",
            "calls",
            "actions",
            "allowance",
            "input_estimate",
            "output_estimate",
            "origins",
            "unauthorized",
        ]:
            if old[k] != new[k]:
                accounting[k] += 1
    inventory = {
        "runs": output,
        "posthoc_teacher_diagnostics": trace_summary(panel),
        "availability_and_dispatch": approved_groups,
        "transfer_by_cohort": by_cohort,
        "matched_approved_vs": contrasts,
        "accounting_rerun_differences": dict(accounting),
        "sha256": {
            p.name: digest(p)
            for p in [
                HOME / "panel.json",
                HOME / "discontinued.json",
                *(HOME / (name + ".jsonl") for name in runs),
            ]
        },
    }
    for filename, content in [
        ("summary.json", json.dumps(inventory, indent=2) + "\n"),
        ("index.tsv", table.getvalue()),
        ("matched.tsv", paired_table(panel, runs, selected)),
    ]:
        path = HOME / filename
        if write:
            path.write_text(content)
        assert path.read_text() == content
    print("Input and schedule validated. Output files match the derived summaries.")
    for run, info in output.items():
        print(run, len(runs[run]), "attempts", info["all_records"]["problems"])
        for policy, data in info["transfer"].items():
            print(" ", policy, data["all"]["verified"], "of", data["all"]["attempts"], "credited")
    print("Paired outcomes", contrasts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
