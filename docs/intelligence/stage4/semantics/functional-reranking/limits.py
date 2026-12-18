"""Descriptive diagnostics only. No outputs from this module enter calibration."""

from collections import Counter

import numpy as np

from evidence import V4, digest, table
from temporal.reliability import estimate, no_terms
from transfer import ALL, cases


PREVIOUS = "2e52ffd621ce3627d0f4122ca7a458173619d13c2d46ccf356475111e5776abd"


def reachable(r, policy):
    # Representatives for both high-uncertainty branches, a match, a
    # nonmatch, and an undecided opinion. Those are the only score-dependent
    # branches in the frozen verdict function. This is an optimistic bound
    # with a separate oracle for each row, never an available runtime policy.
    if "features" not in r:
        return {r["prediction"]}
    extremes = ((.2, .8, 0.), (0., 1., 0.), (0., 0., 1.), (1., 0., 0.), (.35, .2, .45))
    return {policy.verdict(r["features"], score, r["audience"], r["category"]) for score in extremes}


def separation(positive, negative):
    def scores(row):
        values = {k: v["score"] for k, v in row["probes"].items()}
        return {
            "F": values["F"], "I": values["I"][1], "E_contradiction": values["E"][0],
            "one_minus_E": 1 - values["E"][1],
            "role": row["features"]["role_entailment"], "function": row["features"]["function"],
        }

    def rank(data, name):
        return [scores(r)[name] for r in data]

    groups = sorted({r["catalog"] for r in positive + negative})
    auc, intervals = {}, {}
    valid = 0
    if positive and negative:
        # Every comparison inherits the multiplicities of both source
        # inventories. Keep tied scores as half a win. A sample containing
        # only one class has an undefined statistic and is reported as such.
        count = len(groups)
        yes_index, no_index = [
            np.array([groups.index(r["catalog"]) for r in group]) for group in (positive, negative)
        ]
        draws = np.random.default_rng(20261217).integers(count, size=(10000, count))
        multiplicity = np.zeros_like(draws, dtype=float)
        np.add.at(multiplicity, (np.arange(len(draws))[:, None], draws), 1.)
        den = (multiplicity @ np.bincount(yes_index, minlength=count)) * (
            multiplicity @ np.bincount(no_index, minlength=count)
        )
        mask = den > 0
        valid = int(mask.sum())
        for key in scores(positive[0]):
            yes, no = np.array(rank(positive, key))[:, None], np.array(rank(negative, key))[None, :]
            outcomes = (yes > no) + .5 * (yes == no)
            auc[key] = float(outcomes.mean())
            cells = np.zeros((count, count))
            np.add.at(cells, (yes_index[:, None], no_index[None, :]), outcomes)
            num = ((multiplicity @ cells) * multiplicity).sum(axis=1)
            if count > 1 and valid:
                intervals[key] = np.quantile(num[mask] / den[mask], (.025, .975)).tolist()
    return {
        "positives": len(positive), "negatives": len(negative), "rank_auc": auc, "catalogs": len(groups),
        "valid_resamples": valid, "catalog_bootstrap95": intervals,
    }


def limits(semantic, newdev, roles, comparisons):
    from report import LABELS, policy, proportion

    past = V4 / "temporal/results/predictions.jsonl"
    if digest(past) != PREVIOUS:
        raise ValueError("Previous diagnostic changed")
    former = table(past)
    tokens = {i["id"]: no_terms(i) for p in ALL for i, _ in cases(p, newdev)}
    changes, fixed = [], []
    for r in semantic:
        previous = former[r["id"]]["candidate"]
        if previous != r["prediction"]:
            changes.append({
                "id": r["id"], "panel": r["panel"], "truth": r["truth"], "before": previous, "after": r["prediction"],
            })
        possible = reachable(r, policy)
        if r["prediction"] not in possible:
            raise ValueError("Missing verdict path")
        r["ceiling"] = r["truth"] in possible
        r["route"] = estimate(r, policy, LABELS)["route"]
        if not r["ceiling"]:
            fixed.append({
                "id": r["id"], "panel": r["panel"], "truth": r["truth"], "stratum": r["stratum"],
                "route": r["route"], "method": r["method"], "reachable": sorted(possible),
            })
    diagnostics = {}
    for p in (*ALL, "pooled"):
        selected = [r for r in semantic if p == "pooled" or r["panel"] == p]
        decidable = [r for r in selected if r["truth"] != "unknown"]
        paraphrases = [r for r in selected if r["stratum"] == "paraphrase" and r["truth"] == "match"]
        misses = [r for r in paraphrases if r["prediction"] != "match"]
        no_overlap = [r for r in paraphrases if tokens[r["id"]]]
        indirect = [r for r in selected if r["stratum"] in roles and r["truth"] != "match"]
        learned = [r for r in indirect if "features" in r]
        diagnostics[p] = {
            "upper_bound": {
                "replacement_utility": proportion(decidable, lambda r: r["ceiling"]),
                "residual_utility": proportion(
                    decidable, lambda r: r["ceiling"] if r["free"] else r["truth"] == r["prediction"],
                ),
                "replacement_paraphrase": proportion(paraphrases, lambda r: r["ceiling"]),
                "residual_paraphrase": proportion(
                    paraphrases, lambda r: r["ceiling"] if r["free"] else r["prediction"] == "match",
                ),
            },
            "decidable_errors_invariant_to_reweighting": dict(sorted(Counter(
                r["route"] for r in decidable if not r["ceiling"]
            ).items())),
            "paraphrase_miss_routes": dict(sorted(Counter(r["route"] for r in misses).items())),
            "all_paraphrases_vs_roles": separation([r for r in paraphrases if "features" in r], learned),
            "misses_vs_roles": separation([r for r in misses if "features" in r], learned),
            "role_and_no_overlap": {
                key: {
                    "role_admissions": sum(r[key] == "match" for r in indirect),
                    "role_n": len(indirect), "no_overlap_n": len(no_overlap),
                    "no_overlap_correct": sum(r[key] == "match" for r in no_overlap),
                }
                for key in comparisons
            },
        }
    return {"changed_from_v41": changes, "errors_invariant_to_reweighting": fixed, "diagnostics": diagnostics}
