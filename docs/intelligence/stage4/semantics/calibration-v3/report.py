"""Reproduce v3, check the frozen policy, and compare two complete offline replays."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

import numpy as np

from panels import CALIBRATION, DIAGNOSTIC, DIGEST, HERE, RESERVE, cases

# Keep the original released definitions for balanced F1, whole-catalog
# resampling, Wilson intervals and the numerical softmax implementation.
sys.path.insert(0, str(HERE.parent / "calibration-v2"))
from calibrate import LABELS, metrics, policy, proportion, softmax  # noqa: E402

PANELS = CALIBRATION + DIAGNOSTIC
FEATURES = tuple(policy._WEIGHTS)
OPTIONAL = ("detail_offering", "detail_function")
BASE, FULL, CATALOG, PANEL = "baseline", "candidate", "left_out_catalog", "left_out_panel"


def fit(x, y, detail_index=None):
    """Fit with fold-local scaling and capped influence of description length."""
    mu = x.mean(axis=0)
    scale = x.std(axis=0).clip(min=.12)
    design = np.column_stack(((x - mu) / scale, np.ones(len(y))))
    expected = np.eye(len(LABELS))[y]
    weights = 1 / np.sqrt(np.maximum(expected.mean(axis=0) * len(LABELS), .10))
    row_weight = (expected @ weights)[:, None]
    rate = 1 / (.10 + np.linalg.norm(design, 2) ** 2 / (2 * len(y)))
    w = np.zeros((design.shape[1], len(LABELS)))
    for _ in range(220):
        gradient = design.T @ ((softmax(design @ w) - expected) * row_weight) / len(y)
        gradient[:-1] += .025 * w[:-1]
        w -= rate * gradient
        if detail_index is not None:
            # Length can inform evidentiary sufficiency. It must have
            # limited influence on membership among decidable records.
            negative, _, positive = w[detail_index]
            center = (negative + positive) / 2
            offset = np.clip((positive - negative) / 2, -.20, .20)
            w[detail_index, 0], w[detail_index, 2] = center - offset, center + offset
    slopes = w[:-1] / scale[:, None]
    return np.vstack((slopes, w[-1] - mu @ slopes))


def read_jsonl(path):
    entries = {}
    for row in map(json.loads, path.read_text().splitlines()):
        key = row["id"]
        if key in entries:
            raise ValueError("Duplicate id")
        entries[key] = row
    return entries


def load(directory, reserve):
    versions = {k: read_jsonl(directory / k / "signals.jsonl") for k in (BASE, FULL)}
    rows = []
    identities = {}
    for panel in PANELS:
        for item, truth in cases(panel, reserve):
            key = item["id"]
            predictions = {name: table.pop(key) for name, table in versions.items()}
            if any(x["prediction"] not in LABELS or x["method"] == "unavailable" for x in predictions.values()):
                raise ValueError("Invalid prediction")
            candidate = predictions[FULL]
            if "features" in candidate:
                if (tuple(candidate["features"]) not in (FEATURES, FEATURES + OPTIONAL)
                        or candidate["audience"] not in {"match", "unknown"}
                        or type(candidate["category"]) is not bool
                        or not all(math.isfinite(v) for v in candidate["features"].values())):
                    raise ValueError("Invalid candidate evidence")
            signature = (item["name"], item["description"], item.get("label"), tuple(item.get("tags", [])))
            if (item["operation"] == "semantic" and
                    identities.setdefault(signature, truth["catalog"]) != truth["catalog"]):
                raise ValueError("Repeated record crosses a catalog boundary")
            rows.append({
                **candidate, **truth, "panel": panel, "operation": item["operation"], "record": signature,
                **{name: result["prediction"] for name, result in predictions.items()},
            })
    if any(versions.values()):
        raise ValueError("Unexpected signal id")
    semantic = [r for r in rows if r["operation"] == "semantic"]
    for task in {r["task"] for r in semantic}:
        if len({r["catalog"] for r in semantic if r["task"] == task}) != 1:
            raise ValueError("An objective crosses folds")
    for catalog in {r["catalog"] for r in semantic}:
        if len({r["panel"] for r in semantic if r["catalog"] == catalog}) != 1:
            raise ValueError("A catalog crosses releases")
    return rows


def classify(rows, group, output, fields=FEATURES, *, cap=True, supporting=True):
    active = [r for r in rows if "features" in r]
    for r in rows:
        if "features" not in r:
            r[output] = r[FULL]
    x = np.array([[r["features"][k] for k in fields] for r in active])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    folds = np.array([r[group] for r in active])
    train = np.array([r["panel"] in CALIBRATION for r in active])
    index = fields.index("detail") if cap else None
    result = np.zeros((len(x), len(LABELS)))
    for key in sorted(set(folds[train])):
        test = folds == key
        keep = train & ~test
        w = fit(x[keep], y[keep], index)
        result[test] = softmax(x[test] @ w[:-1] + w[-1])
    weights = fit(x[train], y[train], index).round(9)
    fitted = softmax(x @ weights[:-1] + weights[-1])
    result[~train] = fitted[~train]
    for row, cross, full in zip(active, result, fitted, strict=True):
        evidence = row["features"]
        if not supporting:
            evidence = {k: v for k, v in evidence.items() if k not in OPTIONAL}
        context = row["audience"], row["category"]
        row[output] = policy.verdict(evidence, cross, *context)
        if output == CATALOG and policy.verdict(evidence, full, *context) != row[FULL]:
            raise ValueError(f"Policy replay disagreement on {row['id']}")
    return weights


def f1(rows, field, label):
    truth = sum(r["truth"] == label for r in rows)
    asserted = sum(r[field] == label for r in rows)
    tp = sum(r["truth"] == r[field] == label for r in rows)
    return 2 * tp / (truth + asserted) if truth + asserted else None


def summarize(rows, field):
    summary = metrics(rows, field)
    tasks = defaultdict(list)
    for row in rows:
        tasks[row["task"]].append(row)
    summary.update(
        distinct_records=len({r["record"] for r in rows}),
        learned_assessments=sum("features" in r for r in rows),
        macro_positive_f1=mean(f1(grp, field, "match") for grp in tasks.values()),
        pooled_f1={label: f1(rows, field, label) for label in LABELS},
        generic_controls_asserted=sum(
            r["truth"] == "nonmatch" and r["stratum"] == "generic_control" and r[field] == "match" for r in rows
        ),
    )
    if field == BASE:
        summary.pop("learned_assessments")
    return summary


def groups(rows):
    return {**{panel: [r for r in rows if r["panel"] == panel] for panel in PANELS}, "pooled": rows}


def resources(directory, rows, revision):
    path = directory / revision
    costs = read_jsonl(path / "timings.jsonl")
    checks = json.loads((path / "resources.json").read_text())
    if checks["inputs"] != DIGEST or set(costs) != {r["id"] for r in rows}:
        raise ValueError("Incomplete resource accounting")
    if sum(b["rows"] for b in checks["batches"]) != len(rows):
        raise ValueError("Missing batch")
    for measure in ("pairs", "tokens", "cache_hits", "unavailable"):
        if sum(b[measure] for b in checks["batches"]) != sum(row[measure] for row in costs.values()):
            raise ValueError("Batch and row accounting differ")
    totals = {}
    for name, group in groups(rows).items():
        records = [costs[r["id"]] for r in group]
        elapsed = sorted(v["elapsed_us"] / 1000 for v in records)
        cpu = sorted(v["cpu_us"] / 1000 for v in records)
        totals[name] = {
            "assessments": len(records), "call_histogram": dict(sorted(Counter(
                v["pairs"] + v["cache_hits"] for v in records).items())),
            "elapsed_s": sum(elapsed) / 1000, "cpu_s": sum(cpu) / 1000,
            "median_ms": median(elapsed), "p95_ms": elapsed[math.ceil(.95 * len(elapsed)) - 1],
            "median_cpu_ms": median(cpu), "p95_cpu_ms": cpu[math.ceil(.95 * len(cpu)) - 1],
            **{k: sum(v[k] for v in records) for k in ("pairs", "tokens", "cache_hits", "unavailable")},
        }
    return {
        "revision": checks["revision"], "policy": checks["policy"], "asset": checks["asset"],
        "peak_rss_kib_linux": max(b["process_peak_rss_kib_linux"] for b in checks["batches"]),
        "batch_cpu_s": sum(b["cpu_s"] for b in checks["batches"]),
        "batch_wall_s": sum(b["wall_s"] for b in checks["batches"]), "timing": totals,
    }


def report(directory, reserve, out):
    rows = load(directory, reserve)
    semantic = [r for r in rows if r["operation"] == "semantic"]
    exact = [r for r in rows if r["operation"] != "semantic"]
    by_panel = groups(semantic)
    summary = {
        "resources": {key: resources(directory, rows, key) for key in (BASE, FULL)},
        "exact": {
            key: {op: proportion([r for r in exact if r["operation"] == op], lambda r: r[key] == r["truth"])
                  for op in ("exact_tag", "exact_label")}
            for key in (BASE, FULL)
        },
    }
    for name, options in (
        ("without_reverse", {"fields": tuple(k for k in FEATURES if not k.startswith("reverse_"))}),
        ("without_focus", {"fields": tuple(k for k in FEATURES if not k.startswith("focus_"))}),
        ("without_length_cap", {"cap": False}),
        ("without_clause_check", {"supporting": False}),
    ):
        classify(semantic, "catalog", name, **options)
        summary[name] = {key: summarize(grp, name) for key, grp in by_panel.items()}
    classify(semantic, "panel", PANEL)
    weights = classify(semantic, "catalog", CATALOG)
    expected = np.array([*policy._WEIGHTS.values(), policy._BIAS])
    change = float(np.abs(weights - expected).max())
    if change > 1e-8:
        raise ValueError(f"Coefficient drift {change}")
    summary["max_coefficient_delta"] = change
    for key in (BASE, FULL, CATALOG, PANEL):
        summary[key] = {p: summarize(grp, key) for p, grp in by_panel.items()}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "predictions.jsonl").open("x") as stream:
        for r in rows:
            result = {k: r[k] for k in ("id", BASE, FULL, CATALOG, PANEL) if k in r}
            stream.write(json.dumps(result, separators=(",", ":")) + "\n")
    with (out / "diagnostics.json").open("x") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"Verified {len(semantic)} semantic and {len(exact)} exact assessments. Coefficient delta {change}.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--results", type=Path, default=HERE / "results")
    cli.add_argument("--reserve", type=Path, default=RESERVE)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report(args.results, args.reserve, args.out)
