"""Grade the declared experiments on every released panel, including adverse cases."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from evidence import HERE, NEWDEV, REVISION, V4, write
from observations import load
from transfer import ALL, TRAIN

ROLES = {
    "accessory", "integration", "builder", "builder_input", "mention", "comparison_or_reference",
    "tutorial", "recruitment",
}
SCORES = ("assessments", "catalogs", "objectives", "macro_f1", "lowest_f1", "catalog_bootstrap95", "by_objective", "precision", "coverage", "utility",
          "paraphrase_recall", "unknown_recall", "accuracy", "negative_controls", "confusion")


def budget(rows, arm):
    calls, probes, contexts = [], [], set()
    for row in rows:
        need = (
            arm.family == "replace" and bool(row["probes"])
            or arm.family == "residual" and row["free"]
        )
        count = row["calls"]
        if need:
            if arm.family == "residual":
                count += len(arm.probes)
            for name in arm.probes:
                observation = row["probes"][name]
                contexts.add((row["batch"], observation["key"]))
                probes.append(observation)
        if count > 8:
            raise ValueError("Arm exceeded eight pairs")
        calls.append(count)
    return {
        "requests": sum(calls), "maximum": max(calls),
        "observations": len(probes), "unique_probes_per_batch_total": len(contexts),
        "new_pairs": sum(p["pairs"] for p in probes),
        "input_tokens_for_new_pairs": sum(p["tokens"] for p in probes),
        "observed_cpu_s_for_new_pairs": sum(p["cpu_us"] for p in probes) / 1e6,
    }


def transitions(rows, baseline, field):
    return {
        "n": len(rows),
        "truth": dict(sorted(Counter(r["truth"] for r in rows).items())),
        "correct": sum(r[field] == r["truth"] for r in rows),
        "fixed": sum(r[baseline] != r["truth"] == r[field] for r in rows),
        "lost": sum(r[baseline] == r["truth"] != r[field] for r in rows),
        "false_positives": sum(r[field] == "match" != r["truth"] for r in rows),
        "new_false_positives": sum(r[baseline] != "match" and r[field] == "match" != r["truth"] for r in rows),
        "missed_positives": sum(r[field] != "match" == r["truth"] for r in rows),
        "abstentions": sum(r[field] == "unknown" != r["truth"] for r in rows),
    }


def measure(semantic, field, baseline, reference):
    from audit import comparisons, gate
    from report import metrics

    scores = {}
    failures = []
    for panel in (*ALL, "pooled"):
        rows = [r for r in semantic if panel == "pooled" or r["panel"] == panel]
        computed = metrics(rows, field)
        values = {k: computed[k] for k in SCORES}
        values["generic_controls_asserted"] = sum(
            r["stratum"] == "generic_control" and r["truth"] == "nonmatch" and r[field] == "match" for r in rows
        )
        scores[panel] = values
        if panel in TRAIN:
            checks = gate(values)
            failures.extend([panel, key] for key in checks["failed"])
            failures.extend([panel, "unverified_" + key] for key in checks["unverified"])
        if panel == "controls" and values["accuracy"]["correct"] != 72:
            failures.append([panel, "companion_errors"])
        if reference and panel in ("challenge", "stress"):
            if values["macro_f1"] < reference[panel]["macro_f1"]:
                failures.append([panel, "macro_regression"])
            if values["precision"]["rate"] < reference[panel]["precision"]["rate"]:
                failures.append([panel, "precision_regression"])
    strata = defaultdict(list)
    for row in semantic:
        strata[row["stratum"]].append(row)
        row["reference"] = row[baseline]
        row["candidate"] = row[field]
    effects = comparisons(semantic, {"reference": reference or scores, "candidate": scores})
    for panel in ALL:
        if effects[panel]["new_false_positives"] > effects[panel]["removed_false_positives"]:
            failures.append([panel, "more_false_positives"])
    role_admissions = [
        r["id"] for r in semantic
        if r["stratum"] in ROLES and r[baseline] != "match" and r[field] == "match" != r["truth"]
    ]
    if role_admissions:
        failures.append(["pooled", "new_role_admissions"])
    changes = {key: transitions(group, baseline, field) for key, group in sorted(strata.items())}
    paraphrases = transitions([r for r in strata["paraphrase"] if r["truth"] == "match"], baseline, field)
    if field.endswith("/panel") and paraphrases["fixed"] <= paraphrases["lost"]:
        failures.append(["pooled", "no_paraphrase_gain"])
    return {
        "scores": scores, "paired": effects, "strata": changes, "failed": failures,
        "new_role_admissions": role_admissions,
        "role_total": transitions([r for r in semantic if r["stratum"] in ROLES], baseline, field),
    }


def validate_controls(rows):
    """Independently replay the original three-panel and expanded four-panel refits."""
    from estimators import classify, legacy

    for group in (None, "panel", "catalog"):
        level = group or "full"
        if group:
            field = legacy(rows, group, "prediction")
            if any(r[field] != r["reference/" + level] for r in rows):
                raise ValueError("Historical split control drift")
        field = classify(rows, "refit", group, stage="prediction")
        if any(r[field] != r["refit/" + level] for r in rows):
            raise ValueError("Four-panel split control drift")


def score(args):
    semantic, exact, usage = load(args)
    from limits import limits
    from report import proportion
    from reranking import ARMS, LEVELS, estimate

    literal = {op: proportion([r for r in exact if r["operation"] == op], lambda r: r["prediction"] == r["truth"])
               for op in ("exact_label", "exact_tag")}
    if any(value["rate"] != 1 for value in literal.values()):
        raise ValueError("Literal accuracy is required")
    for level in LEVELS:
        estimate(semantic, level)
    validate_controls(semantic)
    charges = {a.name: budget(semantic + exact, a) for a in ARMS}
    summary = {"revision": REVISION, "resources": usage, "arms": charges, "literal": literal, "comparisons": {}}
    details = summary["comparisons"]
    for arm in ARMS:
        for level in LEVELS:
            key = arm.name + "/" + level
            baseline = "reference/" + level
            reference = details.get(baseline, {}).get("scores")
            result = measure(semantic, key, baseline, reference)
            details[key] = result
            v = result["scores"]["newdev"]
            print(key.ljust(28), *(f"{v[k]['rate']:.4f}" for k in ("precision", "utility", "paraphrase_recall")),
                  f"{v['macro_f1']:.4f}", len(result["failed"]), flush=True)
    eligible = [
        arm.name for arm in ARMS[2:] if all(not details[f"{arm.name}/{level}"]["failed"] for level in LEVELS)
    ]

    def rank(name):
        scores = details[name + "/panel"]["scores"]
        return -min(scores[p]["macro_f1"] for p in TRAIN), charges[name]["observations"], name

    summary["vote_order"] = list(details)
    summary["eligible_for_runtime_review"] = sorted(eligible, key=rank)
    args.out.mkdir(exist_ok=True, parents=True)
    write(args.out / "diagnostics.json", summary)
    write(args.out / "limits.json", limits(semantic, args.newdev, ROLES, details))
    with (args.out / "predictions.jsonl").open("x") as dest:
        for row in semantic + exact:
            votes = [row[k] for k in details] if row["operation"] == "semantic" else [row["prediction"]] * len(details)
            entry = {k: row[k] for k in ("id", "panel", "operation", "stratum", "truth", "calls", "free")}
            entry.update(votes=votes, learned="features" in row)
            dest.write(json.dumps(entry, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    sys.path.insert(0, str(V4))
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--results", type=Path, default=HERE / "results")
    cli.add_argument("--out", type=Path, required=True)
    score(cli.parse_args())
