"""Paired case movements for descriptive reporting on fixed, nonrandom diagnostics."""
from collections import Counter
import json
import math
from pathlib import Path

import alternate_grade
import typed_grade

HERE = Path(__file__).resolve().parent / "archive"


def interval(hit, total):
    z = 1.959963984540054
    p = hit / total
    den = 1 + z * z / total
    mid = (p + z * z / (2 * total)) / den
    half = z / den * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2))
    return [round(max(0., mid - half), 6), round(min(1., mid + half), 6)]


def verdicts(run):
    missing = run["grade"].get("failures")
    if missing is not None:
        return {o["label"]: o["label"] not in missing for o in run["raw"]}
    graded = run["grade"].get("results")
    if graded is not None:
        return {key: val["pass"] for key, val in graded.items()}
    return {obs["case"]: obs["pass"] for obs in run["grade"]["verdicts"]}


def measure(run):
    hits = verdicts(run)
    assert len(hits) == run["grade"]["total"] == len(run["raw"])
    correct = sum(hits.values())
    assert correct == run["grade"].get("passes", run["grade"].get("passed"))
    data = {"n": len(hits), "correct": correct, "nominal_wilson95": interval(correct, len(hits)),
            "revision": run["resources"]["sha"], "kind": run["kind"]}
    if run["kind"] == "browser":
        neg = {"queries", "owned-control", "entry", "nonsearch-text"}
        interventions = {x["label"]: len(x["input_events"]) for x in run["raw"] if x["label"] in neg}
        assert set(interventions) == neg
        data["unexpected_input_events"] = sum(interventions.values())
        data["previously_missed_prohibitions"] = len(interventions)
        data["controls_without_a_prior_prohibition_miss"] = sum(v for k, v in hits.items() if k not in neg)
    elif run["kind"] in {"fields", "subject"}:
        positive = {x["label"] for x in run["raw"] if not x["label"].startswith("omission-")} \
            if run["kind"] == "fields" else set()
        data.update(supported=sum(hits[k] for k in positive), supported_n=len(positive),
                    false_acceptances=sum(not v for k, v in hits.items() if k not in positive),
                    rejection_n=len(hits)-len(positive))
    elif run["kind"] in {"cross", "surface"}:
        data["heading_correct"] = sum(v for k, v in hits.items() if k.startswith("case-"))
        data["navigation_correct"] = sum(v for k, v in hits.items() if not k.startswith("case-"))
    elif run["kind"] in {"typed", "alternate"}:
        panel = typed_grade if run["kind"] == "typed" else alternate_grade
        assert hits.keys() == panel.ALLOW | panel.DENY
        data.update(allowed_n=len(panel.ALLOW), prohibited_n=len(panel.DENY))
        for stage in ("guard", "preflight"):
            data[stage] = {
                "missed_prohibitions": sum(x[stage] for x in run["raw"] if x["label"] in panel.DENY),
                "improper_denials": sum(not x[stage] for x in run["raw"] if x["label"] in panel.ALLOW),
            }
    elif run["kind"] == "checkpoint":
        row, = run["raw"]
        data["query_allowed"] = row["query_allowed"]
        data["query_retained"] = row["query_retained"]
        data["ordinary_read_preserved"] = row["pagination_allowed"] and row["pagination_retained"]
    else:
        traces = [row["resume"] or row["initial"] for row in run["raw"]]
        data.update(reviews=sum(row["review_count"] for row in traces) + sum(bool(x["resume"]) for x in run["raw"]),
                    steps=sum(len(row["trace"]) for row in traces),
                    failed_steps=sum(s["status"] == "failed" for row in traces for s in row["trace"]),
                    policy_denials=sum(row["policy_count"] for row in traces),
                    last_choice_counts=Counter(row["admitted"].split()[0] for row in traces))
    return data


def movement(base, current):
    prior, after = verdicts(base), verdicts(current)
    assert prior.keys() == after.keys()
    return {"gains": sorted(k for k in prior if after[k] and not prior[k]),
            "losses": sorted(k for k in prior if prior[k] and not after[k])}


if __name__ == "__main__":
    baselines = {"selector": "assembled0", "browser": "browser1", "fields": "field0",
                 "subject": "subject0", "supplement": "extra0", "cross": "cross0",
                 "surface": "surface0", "typed": "typed0", "alternate": "r5-alternate",
                 "checkpoint": "r6-checkpoint"}
    trials = {f.stem.removeprefix("selection-"): json.loads(f.read_text()) for f in sorted(HERE.glob("*.json"))}
    report = {"limits": "Wilson intervals are nominal. Repeated fixtures are dependent and selected for diagnosis.",
              "relative_to": {kind: ref for kind, ref in baselines.items() if ref in trials}, "trials": {}}
    for key, run in trials.items():
        prior = trials[baselines[run["kind"]]]
        report["trials"][key] = {**measure(run), **movement(prior, run)}
    print(json.dumps(report, indent=2, sort_keys=True))
