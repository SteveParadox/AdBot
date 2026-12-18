"""Grade complete replays and grouped development refits using the retired definitions."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median

import numpy as np

from transfer import ALL, HERE, INPUTS, NEWDEV, TRAIN, cases
from estimators import ESTIMATORS, classify, legacy
from report import LABELS, policy, proportion, read_jsonl, summarize

REVISIONS = {
    "baseline": "9090835678053718a2ca9fbc4aa1cf203fe48cc7",
    "baseline-stress": "9090835678053718a2ca9fbc4aa1cf203fe48cc7",
    "parser": "9c673f0e79026016e0c21ec1273c40924a3e72b3",
    "roles": "25912b11ce4bbcc8246492d58d4eaf31a832b74c",
    "scope": "26f0feb6c87719ef850b5f4f3745ee2a1aa1ce6f",
    "candidate": "c7c2d186632763d93571f9e8a131684a08b02331",
}


def load(directory, newdev):
    tables, resources = {}, {}
    for key, revision in REVISIONS.items():
        path = directory / key
        meta = json.loads((path / "resources.json").read_text())
        expected = INPUTS
        if key == "baseline":
            expected = {k: v for k, v in INPUTS.items() if k != "constraint-stress.json"}
        if key == "baseline-stress":
            expected = {"constraint-stress.json": INPUTS["constraint-stress.json"]}
        if (meta["revision"] != revision or meta["inputs"] != expected or meta["ai_provider"] != "disabled"
                or meta["limits"] != {"batch_rows": 64, "seconds": 180, "pairs": 512}):
            raise ValueError(f"Input or revision error for {key}")
        table = read_jsonl(path / "signals.jsonl")
        costs = read_jsonl(path / "timings.jsonl")
        if table.keys() != costs.keys() or sum(b["rows"] for b in meta["batches"]) != len(costs):
            raise ValueError("Missing costs or rows")
        if any(x["pairs"] + x["cache_hits"] > 8 or x["unavailable"] for x in costs.values()):
            raise ValueError("Invalid resource accounting")
        for measure in ("pairs", "tokens", "cache_hits", "unavailable"):
            if sum(b[measure] for b in meta["batches"]) != sum(v[measure] for v in costs.values()):
                raise ValueError("Inconsistent costs")
        if any(r["prediction"] not in LABELS or r["method"] == "unavailable" for r in table.values()):
            raise ValueError("Invalid verdict")
        tables[key] = table
        resources[key] = (meta["batches"], costs)
    rows = []
    signatures, objectives, catalogs = {}, {}, {}
    for panel in ALL:
        for item, annotation in cases(panel, newdev):
            key = item["id"]
            reference = tables["baseline-stress" if panel == "stress" else "baseline"].pop(key)
            parser = tables["parser"].pop(key, reference)
            roles = tables["roles"].pop(key, parser)
            scope = tables["scope"].pop(key)
            candidate = tables["candidate"].pop(key)
            for actual in (scope, candidate):
                if "features" not in actual:
                    continue
                features = actual["features"]
                if (not set(policy._WEIGHTS).issubset(features) or not all(math.isfinite(v) for v in features.values())
                        or actual["audience"] not in {"match", "unknown"} or type(actual["category"]) is not bool):
                    raise ValueError("Incomplete feature set")
                values = policy.distribution(features)
                if policy.verdict(features, values, actual["audience"], actual["category"]) != actual["prediction"]:
                    raise ValueError("Signal replay does not reproduce the frozen policy")
            signature = (item["name"], item["description"], item.get("label"), tuple(item.get("tags", [])))
            if item["operation"] == "semantic":
                # A changed fixture sharing a catalog or signature would
                # require a grouped union before any statistical refit.
                catalog, task = annotation["catalog"], annotation["task"]
                if (catalogs.setdefault(catalog, panel) != panel or objectives.setdefault(task, catalog) != catalog
                        or signatures.setdefault(signature, catalog) != catalog):
                    raise ValueError("Repeated records or objectives crossing training boundaries")
            rows.append({
                "id": key, **annotation, "panel": panel, "record": signature, "operation": item["operation"],
                "signals": {"scope": scope, "candidate": candidate}, "candidate": candidate["prediction"],
                "reference": reference["prediction"], "original": reference.get("features"),
                "parser": parser["prediction"],
                "roles": roles["prediction"], "scope": scope["prediction"],
            })
    if any(tables.values()):
        raise ValueError("Unrecognized signal")
    return rows, resources


def account(resources, *sources):
    batches = [b for key in sources for b in resources[key][0]]
    rows = [r for key in sources for r in resources[key][1].values()]
    result = {
        "assessments": len(rows),
        "calls": dict(sorted(Counter(r["pairs"] + r["cache_hits"] for r in rows).items())),
        "peak_process_rss_kib": max(b["process_peak_rss_kib_linux"] for b in batches),
        **{field: sum(b[field] for b in batches) for field in
           ("pairs", "tokens", "cache_hits", "wall_s", "cpu_s", "unavailable")},
    }
    for field in ("elapsed", "cpu"):
        times = sorted(r[field + "_us"] / 1000 for r in rows)
        result[field + "_median_ms"] = median(times)
        result[field + "_p95_ms"] = times[math.ceil(.95 * len(times)) - 1]
    return result


def diagnostic(semantic, field):
    out = summarize(semantic, field)
    out.pop("learned_assessments", None)
    return out


def gate(scores):
    required = {"precision": .95, "coverage": .90, "utility": .90, "paraphrase_recall": .80,
                "unknown_recall": .75}
    limits = {"macro_f1": .90, "lowest_f1": .60}
    missing = [k for k in required if scores[k] is None]
    failed = [k for k, v in required.items() if scores[k] is not None and scores[k]["rate"] < v]
    failed.extend(k for k, v in limits.items() if scores[k] < v)
    if scores["generic_controls_asserted"]:
        failed.append("negative_controls")
    return {"failed": failed, "unverified": missing}


def comparisons(rows, scores):
    """Resample whole inventories for pairwise differences in objective-balanced F1."""
    result = {}
    for panel in (*ALL, "pooled"):
        observed = [r for r in rows if panel == "pooled" or r["panel"] == panel]
        catalogs = {}
        for row in observed:
            catalogs.setdefault(row["catalog"], set()).add(row["task"])
        before, after = (scores[k][panel]["by_objective"] for k in ("reference", "candidate"))
        clusters = [[after[t] - before[t] for t in sorted(catalogs[c])] for c in sorted(catalogs)]
        interval = None
        if len(clusters) > 1:
            rng = np.random.default_rng(20261217)
            draws = rng.integers(len(clusters), size=(10000, len(clusters)))
            num = np.array([sum(v) for v in clusters])[draws].sum(axis=1)
            den = np.array([len(v) for v in clusters])[draws].sum(axis=1)
            interval = np.quantile(num / den, (.025, .975)).tolist()
        result[panel] = {
            "paired_macro_delta": scores["candidate"][panel]["macro_f1"] - scores["reference"][panel]["macro_f1"],
            "paired_catalog_bootstrap95": interval,
            "corrected": sum(r["reference"] != r["truth"] == r["candidate"] for r in observed),
            "lost": sum(r["reference"] == r["truth"] != r["candidate"] for r in observed),
            "new_false_positives": sum(r["reference"] != "match" and r["candidate"] == "match" != r["truth"]
                                       for r in observed),
            "removed_false_positives": sum(r["candidate"] != "match" and r["reference"] == "match" != r["truth"]
                                           for r in observed),
        }
    return result


def ablate(rows):
    # New clause challenges and missing-recipient deferrals are post-score
    # guards. Reuse the same signals, holding all other decisions fixed.
    for row in rows:
        current = row["signals"]["candidate"]
        prior = row["signals"]["scope"].get("features", {})
        for name in ("without_new_clause_checks", "without_recipient_deferral"):
            row[name] = current["prediction"]
            if "features" not in current:
                continue
            f = current["features"].copy()
            if name == "without_new_clause_checks" and "detail_offering" not in prior:
                f.pop("detail_offering", None)
                f.pop("detail_function", None)
            if name == "without_recipient_deferral":
                f.pop("missing_recipient", None)
            row[name] = policy.verdict(f, policy.distribution(f), current["audience"], current["category"])
    return ["without_new_clause_checks", "without_recipient_deferral"]


def refits(semantic, stage):
    views = [{**r, **r["signals"][stage]} for r in semantic]
    for group in ("panel", "catalog"):
        field = legacy(views, group, stage)
        for row, view in zip(semantic, views, strict=True):
            row[field] = view[field]
        yield field
    for method in ESTIMATORS:
        for group in (None, "panel", "catalog"):
            field = classify(views, method, group, stage)
            name = stage + "_" + field
            for row, view in zip(semantic, views, strict=True):
                row[name] = view[field]
            yield name


def report(directory, newdev, out):
    rows, resources = load(directory, newdev)
    semantic = [r for r in rows if r["operation"] == "semantic"]
    exact = [r for r in rows if r["operation"] != "semantic"]
    versions = ["reference", "parser", "roles", "scope", "candidate"]
    versions.extend(ablate(semantic))
    for stage in ("scope", "candidate"):
        versions.extend(refits(semantic, stage))
    result = {
        "revisions": REVISIONS,
        "resources": {"reference": account(resources, "baseline", "baseline-stress"),
                      **{key: account(resources, key) for key in ("parser", "roles", "scope", "candidate")}},
        "exact": {op: proportion([r for r in exact if r["operation"] == op], lambda r: r["scope"] == r["truth"])
                  for op in ("exact_label", "exact_tag")},
        "scores": {}, "gates": {},
    }
    if any(len({r[k] for k in versions[:5]}) > 1 for r in exact):
        raise ValueError("Literal decisions differ")
    for key in versions:
        groups = {p: diagnostic([r for r in semantic if r["panel"] == p], key) for p in ALL}
        checks = {p: gate(groups[p]) for p in TRAIN}
        reference = result["scores"].get("reference", groups)
        checks.update(
            companion_control_errors=72 - groups["controls"]["accuracy"]["correct"],
            challenge_regressions=[
                k for k in ("macro_f1", "precision")
                if (groups["challenge"][k] if k == "macro_f1" else groups["challenge"][k]["rate"])
                < (reference["challenge"][k] if k == "macro_f1" else reference["challenge"][k]["rate"])
            ],
        )
        groups["pooled"] = diagnostic(semantic, key)
        result["scores"][key] = groups
        result["gates"][key] = checks
        print(key.ljust(25), *(f"{v['macro_f1']:.4f}" for v in groups.values()), flush=True)
    result["comparison"] = comparisons(semantic, result["scores"])
    result["exact_by_panel"] = {
        panel: proportion([r for r in exact if r["panel"] == panel], lambda r: r["candidate"] == r["truth"])
        for panel in ALL
    }
    out.mkdir(exist_ok=True, parents=True)
    with (out / "predictions.jsonl").open("x") as dest:
        for row in rows:
            data = {k: row[k] for k in ("id", "panel", "truth", *versions) if k in row}
            dest.write(json.dumps(data, separators=(",", ":")) + "\n")
    (out / "diagnostics.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--results", type=Path, default=HERE / "results")
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    report(args.results, args.newdev, args.out)
