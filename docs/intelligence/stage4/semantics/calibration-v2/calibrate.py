"""Reproduce v2 coefficients and catalog-held-out diagnostics from a retired panel."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import mean
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from extract import PANEL, SPLITS, source  # noqa: E402
from app.agent import membership_calibration as policy  # noqa: E402

LABELS = ("nonmatch", "unknown", "match")
FEATURES = tuple(policy._WEIGHTS)
CV = "left_out_catalog"
FULL = "deployed_coefficients"


def read_records(directory, signals):
    entries = {}
    for line in signals.read_text().splitlines():
        record = json.loads(line)
        key = record["id"]
        if key in entries:
            raise ValueError("Duplicate signal id")
        if "fixed" in record:
            if set(record) != {"id", "fixed", "method"} or record["fixed"] not in LABELS:
                raise ValueError("Invalid fixed decision")
        elif (set(record) != {"id", "features", "audience", "category"}
              or record["audience"] not in {"match", "unknown"} or type(record["category"]) is not bool):
            raise ValueError("Invalid evidence signal")
        entries[key] = record
    rows = []
    for panel in SPLITS:
        labels = source(directory, panel + ".annotations.json")
        for case in source(directory, panel + ".json"):
            if case["operation"] != "semantic":
                continue
            record = entries.pop(case["id"])
            if "fixed" not in record and tuple(record["features"]) != FEATURES:
                raise ValueError("Changed feature schema")
            rows.append({**record, **labels[case["id"]], "truth": case["truth"], "panel": panel})
    if entries:
        raise ValueError("Unexpected signal id")
    # A catalog may recur across several objectives, and every objective
    # must be contained in one fold. The companion is never a training fold.
    for task in {row["task"] for row in rows}:
        if len({row["catalog"] for row in rows if row["task"] == task}) != 1:
            raise ValueError("An objective crosses folds")
    calibration = {r["catalog"] for r in rows if r["panel"] != "controls"}
    if any(r["catalog"] in calibration for r in rows if r["panel"] == "controls"):
        raise ValueError("Companion inventory appeared in calibration")
    return rows


def softmax(values):
    exponential = np.exp(values - values.max(axis=1, keepdims=True))
    return exponential / exponential.sum(axis=1, keepdims=True)


def fit(x, y):
    """L2-regularized three-class softmax. Only the given fold sets the scale."""
    mu = x.mean(axis=0)
    scale = x.std(axis=0).clip(min=.12)
    design = np.column_stack(((x - mu) / scale, np.ones(len(y))))
    expected = np.eye(len(LABELS))[y]
    # Square-root weighting moderates the imbalance in unresolved examples.
    weights = 1 / np.sqrt(np.maximum(expected.mean(axis=0) * len(LABELS), .10))
    row_weight = (expected @ weights)[:, None]
    rate = 1 / (.10 + np.linalg.norm(design, 2) ** 2 / (2 * len(y)))
    w = np.zeros((design.shape[1], len(LABELS)))
    for _ in range(220):
        error = softmax(design @ w) - expected
        gradient = design.T @ (error * row_weight) / len(y)
        gradient[:-1] += .025 * w[:-1]
        w -= rate * gradient
    # Fold the standardization into the frozen coefficients so production
    # never needs a training set, a fitting library or a per-batch statistic.
    slopes = w[:-1] / scale[:, None]
    return np.vstack((slopes, w[-1] - mu @ slopes))


def classify(rows, features=FEATURES):
    active = [r for r in rows if "fixed" not in r]
    for r in rows:
        if "fixed" in r:
            r[CV] = r[FULL] = r["fixed"]
    x = np.array([[r["features"][k] for k in features] for r in active])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    groups = np.array([r["catalog"] for r in active])
    train = np.array([r["panel"] != "controls" for r in active])
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite feature")
    oof = np.zeros((len(y), len(LABELS)))
    for held in sorted(set(groups[train])):
        test = groups == held
        keep = train & ~test
        w = fit(x[keep], y[keep])
        oof[test] = softmax(x[test] @ w[:-1] + w[-1])
    weights = fit(x[train], y[train]).round(9)
    deployed = softmax(x @ weights[:-1] + weights[-1])
    oof[~train] = deployed[~train]
    for r, validation, frozen in zip(active, oof, deployed, strict=True):
        args = r["audience"], r["category"]
        r[CV] = policy.verdict(r["features"], validation, *args)
        r[FULL] = policy.verdict(r["features"], frozen, *args)
    return weights


def proportion(group, criterion):
    n = len(group)
    if not n:
        return None
    count = sum(bool(criterion(r)) for r in group)
    p, z = count / n, 1.959963984540054
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {"n": n, "correct": count, "rate": p, "wilson95": [max(0., center - radius), min(1., center + radius)]}


def balanced_f1(group, field):
    def f1(label):
        true_positive = sum(r[field] == r["truth"] == label for r in group)
        support = sum(r["truth"] == label for r in group)
        if support == 0:
            raise ValueError("An objective lacks support for one class")
        return 2 * true_positive / (support + sum(r[field] == label for r in group))

    return mean((f1("match"), f1("nonmatch")))


def metrics(rows, field=CV):
    tasks = defaultdict(list)
    for row in rows:
        tasks[row["task"]].append(row)
    per_task = {k: balanced_f1(v, field) for k, v in tasks.items()}
    clusters = defaultdict(list)
    for k, task in tasks.items():
        clusters[task[0]["catalog"]].append(per_task[k])
    interval = None
    if len(clusters) > 1:
        rng = np.random.default_rng(20261217)
        ordered = [clusters[k] for k in sorted(clusters)]
        pick = rng.integers(len(ordered), size=(10000, len(ordered)))
        sums = np.array([sum(group) for group in ordered])[pick].sum(axis=1)
        totals = np.array([len(group) for group in ordered])[pick].sum(axis=1)
        interval = np.quantile(sums / totals, (.025, .975)).tolist()
    certain = [r for r in rows if r["truth"] != "unknown"]
    asserted = [r for r in rows if r[field] == "match"]
    uncertain = [r for r in rows if r["truth"] == "unknown"]
    equivalent = [r for r in rows if r["truth"] == "match" and r["stratum"] == "paraphrase"]
    controls = [r for r in rows if r["truth"] == "nonmatch" and r["stratum"] == "generic_control"]

    def correct(r):
        return r["truth"] == r[field]

    return {
        "assessments": len(rows), "catalogs": len(clusters), "objectives": len(tasks),
        "learned_assessments": sum("fixed" not in r for r in rows),
        "macro_f1": mean(per_task.values()), "catalog_bootstrap95": interval,
        "lowest_f1": min(per_task.values()), "by_objective": per_task,
        "precision": proportion(asserted, correct),
        "coverage": proportion(certain, lambda r: r[field] != "unknown"),
        "utility": proportion(certain, correct),
        "paraphrase_recall": proportion(equivalent, correct),
        "unknown_recall": proportion(uncertain, correct),
        "accuracy": proportion(rows, correct),
        "negative_controls": proportion(controls, correct),
        "confusion": {truth: dict(Counter(r[field] for r in rows if r["truth"] == truth)) for truth in LABELS},
    }


def report(rows, destination):
    destination.mkdir(exist_ok=True, parents=True)
    subsets = {split: [r for r in rows if r["panel"] == split] for split in SPLITS}
    summaries = {}
    for variant, omitted in (
        ("without_reverse", {"reverse"}), ("without_detail", {"detail"}), ("candidate", set()),
    ):
        fields = tuple(k for k in FEATURES if k not in omitted)
        weights = classify(rows, fields)
        summaries[variant] = {k: metrics(group) for k, group in subsets.items()}
    expected = np.array([*policy._WEIGHTS.values(), policy._BIAS])
    difference = float(np.abs(weights - expected).max())
    summaries[FULL] = {k: metrics(group, FULL) for k, group in subsets.items()}
    summaries["max_coefficient_delta"] = difference
    with (destination / "predictions.jsonl").open("x") as output:
        for r in rows:
            record = {"id": r["id"], CV: r[CV], FULL: r[FULL]}
            output.write(json.dumps(record, separators=(",", ":")) + "\n")
    (destination / "diagnostics.json").write_text(json.dumps(summaries, indent=2, allow_nan=False) + "\n")
    if difference > 1e-8:
        raise ValueError(f"Deployed coefficient mismatch {difference}")
    print(f"Checked {len(rows)} assessments. Maximum coefficient deviation {difference}.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--data", type=Path, default=PANEL)
    cli.add_argument("--signals", type=Path, default=HERE / "results" / "signals.jsonl")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report(read_records(args.data, args.signals), args.out)
