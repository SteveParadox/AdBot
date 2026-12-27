"""Join only frozen projections and score with the existing public grader."""

import argparse
from collections import Counter
import os
from pathlib import Path

import numpy as np

from scripts.adbot_gym4.adaptive import grade
from scripts.adbot_gym4.adaptive.challenges import labels
from scripts.adbot_gym4.adaptive.studies.context import agreement
from scripts.adbot_gym4.adaptive.studies.context.assess import reliability
from scripts.adbot_gym4.adaptive.studies.nli.calibration import calibrated, softmax
from scripts.adbot_gym4.adaptive.studies.nli.predict import LABELS, verify
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.adaptive.transfer import material
from scripts.adbot_gym4.frozen import canonical, digest as sha, parse

from .infer import ADAPTIVE, LIMIT, PANELS, inputs
from .policy import ARM, freeze, load, records


def references(name, rows):
    folder = ADAPTIVE / "public" / name
    if name in agreement.PROJECTION:
        agreement.check(name)
        lookup = parse((folder / "map.json").read_bytes())
        source = folder / "cases.jsonl"
        expected = agreement.PANELS[name][0]
        full = material(source, expected)
        keys = labels(source, expected, full)
        order = [lookup[row["id"]] for row in rows]
        if sorted(order) != list(range(len(full))) or any(
            observable(row) != observable(full[i]) for i, row in zip(order, rows, strict=True)
        ):
            raise ValueError("Changed projection")
        return [full[i] for i in order], [keys[i] for i in order], expected
    if name == "language":
        expected = parse((folder / "manifest.json").read_bytes())["files"]["keys.jsonl"]["sha256"]
    else:
        expected = parse((ADAPTIVE / "panels.json").read_bytes())[name]["keys"]
    verify(folder / "keys.jsonl", expected)
    return rows, records(folder / "keys.jsonl"), expected


def calibration(traces, keys, params):
    result = {}
    for model in ("small", "base"):
        pairs = [
            (t["calls"][model]["z"], key["label"])
            for t, key in zip(traces, keys, strict=True)
            if model in t["calls"] and "error" not in t
        ]
        if pairs:
            z, y = zip(*pairs, strict=True)
            for name, p in [
                (model, softmax(np.asarray(z))),
                ("cal_" + model, calibrated(np.asarray(z), params[model])),
            ]:
                trial = [
                    (dict(zip(LABELS, row, strict=True)), key) for row, key in zip(p.tolist(), y, strict=True)
                ]
                result[name] = reliability(trial, 1)
    return result


def usage(rows):
    if any(p["calls"] > LIMIT["max_calls"] or p["tokens"] > LIMIT["max_tokens"] for p in rows):
        raise ValueError("Over budget")
    return dict(
        depth=Counter(r["calls"] for r in rows),
        errors=Counter(r["error"] for r in rows if "error" in r),
        **{k: sum(row[k] for row in rows) for k in ("calls", "tokens", "cpu_us", "elapsed_us")},
    )


def compare(left, right):
    part = list(zip(left, right, strict=True))
    return {
        criterion: Counter(f"{int(a[criterion])}{int(b[criterion])}" for a, b in part)
        for criterion in ("exact", "supported")
    }


def compact(item):
    """The full report retains interval, class, domain and cost detail."""
    s = item["score"]

    def pair(x):
        return [x["n"], x["d"]]

    ci = s["macro_f1_domain_bootstrap"]
    by_domain = s["by_domain"]
    worst = min(by_domain, key=lambda k: by_domain[k]["correct_with_evidence"]["rate"])
    return dict(
        confusion=[[s["confusion"][k][p] for p in (*grade.LABELS, "error")] for k in grade.LABELS],
        macro=s["macro_f1"],
        ci95=ci and ci["interval95"],
        correct=s["correct"]["n"],
        strict=s["correct_with_evidence"]["n"],
        strict_by_class=item["strict_by_class"],
        wrong_abstain=pair(s["wrong_abstention"]),
        justified_abstain=pair(s["appropriate_abstention"]),
        unsupported=pair(s["unsupported_acceptance"]),
        evidence_precision=pair(s["evidence_precision"]),
        directional=pair(s["counterfactual"]["evidenced"]),
        invariant=pair(s["paraphrase"]["evidenced"]),
        worst=[worst, *pair(by_domain[worst]["correct_with_evidence"])],
        p50_us=s["p50_us"],
        p95_us=s["p95_us"],
        **item["usage"],
    )


def overlap(calibration, rows):
    def values(batch):
        return [
            set(" ".join(s.casefold().split()) for s in strings)
            for strings in (
                [row["objective"] for row in batch],
                [row["entity"] for row in batch],
                [p["text"] for row in batch for p in row["passages"]],
            )
        ]

    return dict(
        zip(
            ("objective", "entity", "text"),
            [len(a & b) for a, b in zip(values(calibration), values(rows), strict=True)],
            strict=True,
        )
    )


def analyze(name, out, dest, meta, policy, frozen):
    rows, traces = load(out, name, meta)
    path = out / f"{name}.pred"
    verify(path, frozen["outputs"][name])
    preds = records(path)
    if [r["id"] for r in rows] != [p["id"] for p in preds]:
        raise ValueError("Predictions out of order")
    rows, keys, commitment = references(name, rows)
    details = {}
    judged = {}
    for arm in ARM:
        proposals = [p["results"][arm] for p in preds]
        s, judged[arm] = grade.grade(rows, keys, proposals)
        for entry in (s, *s["by_domain"].values()):
            for metric in ["roles", "contradiction"]:
                entry.pop(metric)
        details[arm] = dict(
            score=s,
            usage=usage(proposals),
            strict_by_class=[
                sum(j["gold"] == label and j["supported"] for j in judged[arm]) for label in grade.LABELS
            ],
        )
    changes = {arm: compare(judged[arm], judged["cascade"]) for arm in ARM if arm != "cascade"}
    agreement_stats = compare(judged["small"], judged["base"])
    agreement_stats["same_wrong_label"] = sum(
        a["label"] == b["label"] != "error" and not a["exact"]
        for a, b in zip(judged["small"], judged["base"], strict=True)
    )
    probabilities = calibration(traces, keys, policy["params"])
    depth = {}
    for i, p in enumerate(preds):
        calls = p["results"]["cascade"]["calls"]
        cell = depth.setdefault(calls, Counter())
        cell["cases"] += 1
        for arm in ("small", "base", "checked_small", "both", "deep", "cascade"):
            cell[arm] += int(judged[arm][i]["supported"])
    decisions = sha(
        canonical([[p["id"], [p["results"][arm].get("actual", {}) for arm in ARM]] for p in preds])
    )
    full = dict(metrics=details, paired=changes, calibration=probabilities, by_depth=depth)
    (dest / f"{name}.json").write_bytes(canonical(full))
    for arm in ("small", "base", "checked_base", "deep", "cascade"):
        s = details[arm]
        print(
            name,
            arm,
            s["score"]["macro_f1"],
            s["score"]["correct_with_evidence"]["n"],
            s["strict_by_class"],
            s["usage"]["calls"],
            flush=True,
        )
    return dict(
        decisions=decisions,
        keys=commitment,
        by_depth=depth,
        overlap_calibration=overlap(records(inputs("calibration")[0]), rows),
        metrics={k: compact(v) for k, v in details.items()},
        paired_to_cascade=changes,
        small_to_base=agreement_stats,
        calibration={key: {k: v[k] for k in ("n", "ece", "brier")} for key, v in probabilities.items()},
    )


def assess(out, dest):
    dest.mkdir(exist_ok=False)
    frozen = parse((out / "predictions.json").read_bytes())
    verify(out / "evaluation.json", frozen["evaluation"])
    meta = parse((out / "evaluation.json").read_bytes())
    if freeze(out) != frozen["policy"] or meta["policy"] != frozen["policy"]:
        raise ValueError("Changed study")
    policy = parse((out / "policy.json").read_bytes())
    results = {panel: analyze(panel, out, dest, meta, policy, frozen) for panel in PANELS}
    report = dict(
        policy=policy,
        calibration_trace=parse((out / "calibration.json").read_bytes()),
        evaluation_trace=meta,
        forecasts=frozen,
        labels=grade.LABELS,
        results=results,
    )
    (dest / "summary.json").write_bytes(canonical(report) + b"\n")


if __name__ == "__main__":
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("dest", type=Path)
    args = cli.parse_args()
    assess(args.out, args.dest)
