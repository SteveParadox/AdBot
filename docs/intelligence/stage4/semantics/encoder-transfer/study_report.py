"""Independent checks of the application coefficients and grouped decision ledgers."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from advantage import affine, monotone  # noqa: E402
from evaluate import ALL, LEVELS, MODELS, SOURCE, load, metrics, read_jsonl, save  # noqa: E402
from audit import comparisons  # noqa: E402
from app.agent import membership_rerank  # noqa: E402

CHOICE = "rr.trigrams.affine.nearer"


def read(path):
    return json.loads(path.read_text())


def self_check():
    observed = np.array([1., 0., 0., 1., 2., 4., 3.])
    target = np.array([4., 1., 1., 5., 1., 8., 8.])
    points = np.arange(5.)
    if not np.allclose(monotone(observed, target, points), [1., 10/3, 10/3, 8., 8.]):
        raise ValueError("Incorrect pooling or ties")
    if not np.allclose(affine(observed, 2 * observed + 3, points), 2 * points + 3):
        raise ValueError("Linear fit mismatch")
    target = read(HERE / "export/coefficients.json")
    if (target["weights"] != {k: list(v) for k, v in membership_rerank._WEIGHTS.items()}
            or target["bias"] != list(membership_rerank._BIAS)
            or target["expected"]["match"] != list(membership_rerank._MEMBER)
            or target["expected"]["nonmatch"] != list(membership_rerank._OTHER)):
        raise ValueError("Application coefficients disagree with export")
    estimates = read_jsonl(HERE / "export/dispatch.jsonl")
    measurements = read_jsonl(HERE / "partial/checks.jsonl")
    if estimates.keys() != measurements.keys():
        raise ValueError("Unpaired rank actions")
    for key, proposal in estimates.items():
        actual = measurements[key]
        if (proposal["logit"] != actual["fresh_logit"] or proposal["approved"] != actual["approved"]
                or proposal["tokens"] != actual["tokens"]):
            raise ValueError("Ranker disagreement")
    return estimates


def expand(raw):
    result = {}
    for key, group in raw.items():
        accepted = [] if key == "control" else key.split(",")
        if len(accepted) != len(set(accepted)):
            raise ValueError("Duplicate changes")
        for name, usage in group["arms"].items():
            if name in result:
                raise ValueError("Duplicate arm")
            result[name] = {
                "accepted": accepted, "estimated_extra": usage, "grades": group["grades"],
                "failed": group["failed"], "unsupported": group["unsupported"],
            }
    return result


def verify_arms(scores, records, mode):
    for outcome in scores.values():
        keys = outcome["accepted"]
        if any(records[k]["reference"][mode] == "match" for k in keys):
            raise ValueError("Original member listed as a gain")
        unsupported = [k for k in keys if records[k]["truth"] != "match"]
        if outcome["unsupported"] != unsupported:
            raise ValueError("Unreported false positive")
        if bool(unsupported) != ("new_unsupported_positive" in outcome["failed"]):
            raise ValueError("Unsupported positive veto missing")


def summarize(items, mode, decision):
    for obs in items:
        obs["baseline"] = obs["reference"][mode]
        obs["candidate"] = "match" if obs["id"] in decision["accepted"] else obs["baseline"]
    basis = [{**obs, "reference": obs["baseline"]} for obs in items]
    groups = {
        panel: [item for item in basis if panel == "pooled" or item["panel"] == panel]
        for panel in (*ALL, "pooled")
    }
    panel_scores = {
        key: {name: metrics(group, key) for name, group in groups.items()}
        for key in ("reference", "candidate")
    }
    for name, scores in panel_scores["candidate"].items():
        for key, value in decision["grades"][name].items():
            if key in scores and scores[key] != value:
                raise ValueError("Irreproducible grade")
    return {
        "effect": comparisons(basis, panel_scores),
        "objective_f1": {
            field: panel_scores[field]["pooled"]["by_objective"] for field in ("reference", "candidate")
        },
        "dispatch": decision["estimated_extra"], "accepted": decision["accepted"],
    }


def main(primary, followup, out):
    estimates = self_check()
    records = read_jsonl(primary / "reference.jsonl")
    reference, meta = load(SOURCE)
    if records.keys() != {r["id"] for r in reference}:
        raise ValueError("Reference coverage changed")
    for row in reference:
        logged = records[row["id"]]
        if (any(logged[k] != row[k] for k in ("panel", "catalog", "truth", "stratum", "task"))
                or row["prediction"] != logged["reference"]["full"]):
            raise ValueError("Reference data changed")
    report = {"population": meta, "selected": CHOICE}
    verified = {}
    for mode in LEVELS:
        before = read(primary / f"{mode}.json")
        after = expand(read(followup / f"{mode}.json"))
        if (len(before) != 1 + 6 * (1 + len(MODELS)) or len(after) != 1 + 15 * len(MODELS)
                or before["control"] != after["control"]):
            raise ValueError("Missing arm or mismatched reference")
        for model in MODELS:
            if before[f"{model}.direct.compact"] != after[f"{model}.all.plain"]:
                raise ValueError("A follow-up altered the original candidate")
        for key, arms in (("initial", before), ("followup", after)):
            verify_arms(arms, records, mode)
            passes = {name for name, stats in arms.items() if not stats["failed"]}
            verified[key] = verified.get(key, passes) & passes
        if mode == "full":
            decision = after[CHOICE]
            if set(decision["accepted"]) != {k for k, v in estimates.items() if v["approved"]}:
                raise ValueError("Changed decisions differ from exported policy")
            if decision["estimated_extra"] != {"pairs": len(estimates), "tokens": sum(v["tokens"] for v in estimates.values())}:
                raise ValueError("Dispatch estimate mismatch")
        report[mode] = summarize(list(records.values()), mode, after[CHOICE])
        report[mode]["initial_failures"] = dict(Counter(k for arm in before.values() for k in arm["failed"]))
        report[mode]["followup_failures"] = dict(Counter(k for arm in after.values() for k in arm["failed"]))
    for phase, directory in (("initial", primary), ("followup", followup)):
        if read(directory / "manifest.json")["qualified"] != sorted(verified[phase]):
            raise ValueError("Qualification disagrees with archived decisions")
        report[phase] = sorted(verified[phase])
    if CHOICE not in report["followup"]:
        raise ValueError("Selected model does not qualify")
    save(out, report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("primary", type=Path)
    cli.add_argument("followup", type=Path)
    cli.add_argument("out", type=Path)
    arguments = cli.parse_args()
    main(arguments.primary, arguments.followup, arguments.out)
