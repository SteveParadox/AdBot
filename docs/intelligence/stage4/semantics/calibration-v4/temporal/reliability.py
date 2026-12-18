"""Describe score reliability and errors after inference, without changing decisions."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import mean
import re

# Same descriptive check as the released Newdev original/verify.py. It is
# evaluated only by the grader, never as a runtime feature.
STOP = set("a an and are at by can for from i in into is me my of on or that the to us which who with".split())


def no_terms(item):
    def terms(text):
        return set(re.findall(r"[^\W_]+", text.casefold())) - STOP

    fields = [item["name"], item["description"], item.get("record_type", ""), item.get("label", "")]
    return not terms(item["subject"]) & terms(" ".join([*fields, *item.get("tags", ())]))


def estimate(row, policy, labels):
    if "features" not in row:
        return {"route": row["method"], "score": None}
    f = row["features"]
    values = policy.distribution(f)
    different, unresolved, member = values
    strongest = labels[max(range(len(values)), key=values.__getitem__)]
    identity = max(f["offering"], f["role_entailment"])
    function = max(f["function"], f["suffix_entailment"])
    if f.get("missing_recipient"):
        route = "missing_recipient"
    elif unresolved >= .55:
        route = "category_support" if row["category"] and different < .10 else "high_uncertainty"
    elif not f["assertion"] and min(identity, function) < policy.log_odds(.03):
        route = "joint_support_floor"
    elif member >= .55:
        route = "scope_gap" if row["audience"] == "unknown" else "positive_estimate"
    else:
        route = "negative_estimate" if different >= member else "below_threshold"
    if "detail_offering" in f:
        reduced = {k: v for k, v in f.items() if k not in ("detail_offering", "detail_function")}
        if policy.verdict(reduced, values, row["audience"], row["category"]) != row["prediction"]:
            route = "clause_challenge"
    return {"route": route, "score": member, "strongest": strongest}


def summarize(rows, proportion):
    paraphrases = [r for r in rows if r["stratum"] == "paraphrase" and r["truth"] == "match"]
    no_overlap = [r for r in paraphrases if r["no_terms"]]
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["catalog"], row["name"])].append(row)
    multiple = [group for group in grouped.values() if len(group) > 1 and all(r["truth"] == "match" for r in group)]
    learned = [r for r in rows if r["score"] is not None]
    reliability = []
    for low, high in ((0., .10), (.10, .30), (.30, .55), (.55, .75), (.75, .90), (.90, 1.)):
        selected = [r for r in learned if low <= r["score"] < high or (r["score"] == 1. == high)]
        if selected:
            reliability.append({
                "interval": [low, high], "mean_estimate": mean(r["score"] for r in selected),
                "actual_positive": proportion(selected, lambda r: r["truth"] == "match"),
                "accepted": proportion(selected, lambda r: r["prediction"] == "match"),
            })
    errors = [r for r in rows if r["truth"] != r["prediction"]]
    return {
        "rows": len(rows), "errors": len(errors),
        "no_shared_content_token_paraphrase_recall": proportion(no_overlap, lambda r: r["prediction"] == "match"),
        "multi_positive": proportion(multiple, lambda g: all(r["prediction"] == "match" for r in g)),
        "error_routes": dict(sorted(Counter(r["route"] for r in errors).items())),
        "missed_paraphrase_routes": dict(sorted(Counter(
            r["route"] for r in paraphrases if r["prediction"] != "match"
        ).items())),
        "model_estimator": {
            "eligible": len(learned),
            "positive_brier": mean((r["score"] - (r["truth"] == "match")) ** 2 for r in learned),
            "positive_reliability": reliability,
            "argmax_correct_final_incorrect": sum(
                r["strongest"] == r["truth"] != r["prediction"] for r in learned
            ),
            "argmax_incorrect_final_correct": sum(
                r["strongest"] != r["truth"] == r["prediction"] for r in learned
            ),
        },
    }


def historical(newdev, sources):
    """Reproduce the motivation for re-testing the two earlier claims."""
    from report import proportion
    from transfer import cases

    old = (newdev / "original/attempts/ref-e0d4ba46-a1/answers.json").read_bytes()
    if sha256(old).hexdigest() != "0a8689f8a2d6c3aa56c34142c687336a285992746bbf525692d38b89f93aeaf6":
        raise ValueError("Changed retired comparison")
    history = {r["id"]: r for r in json.loads(old)}
    keys = {i["id"]: a for i, a in cases("newdev", newdev)}
    if keys.keys() != history.keys():
        raise ValueError("Unpaired retired decisions")
    para = [k for k, a in keys.items() if a["stratum"] == "paraphrase" and a["truth"] == "match"]
    missing = [k for k in para if sources["v4"][k]["prediction"] != "match"]
    output = {"older_reference": "e0d4ba46899748af7e03f64b48e8b8b82b8e7f95"}
    for name, data in {"older": history, **sources}.items():
        matches = [k for k in keys if keys[k]["mode"] == "semantic" and data[k]["prediction"] == "match"]
        output[name] = {
            "precision": proportion(matches, lambda k: keys[k]["truth"] == "match"),
            "paraphrase_recall": proportion(para, lambda k: data[k]["prediction"] == "match"),
            "recognized_v4_misses": proportion(missing, lambda k: data[k]["prediction"] == "match"),
        }
    return output


def evaluate(panels, newdev, sources):
    from report import LABELS, policy, proportion
    from transfer import cases

    result = {
        "retired_newdev_comparison": historical(newdev, sources),
        "shared_estimator_inputs": shared_estimates(panels, newdev, sources),
    }
    for stage, signals in sources.items():
        result[stage] = {}
        for panel in panels:
            rows = []
            for item, annotation in cases(panel, newdev):
                if item["operation"] != "semantic":
                    continue
                raw = signals[item["id"]]
                signed = estimate(raw, policy, LABELS)
                rows.append({**annotation, **signed, "name": item["name"], "prediction": raw["prediction"],
                             "no_terms": no_terms(item)})
            result[stage][panel] = summarize(rows, proportion)
    return result


def shared_estimates(panels, newdev, sources):
    """Compare binary score error on the same eligible rows, without refitting."""
    import numpy as np
    from report import policy
    from transfer import cases

    output = {}
    for panel in panels:
        catalog_errors = defaultdict(list)
        for item, annotation in cases(panel, newdev):
            if item["operation"] != "semantic":
                continue
            entries = [votes[item["id"]] for votes in sources.values()]
            if not all("features" in r for r in entries):
                continue
            actual = annotation["truth"] == "match"
            values = [(policy.distribution(r["features"])[2] - actual) ** 2 for r in entries]
            catalog_errors[annotation["catalog"]].append(values)
        groups = [np.asarray(catalog_errors[name]) for name in sorted(catalog_errors)]
        scores = np.concatenate(groups)
        interval = None
        if len(groups) > 1:
            rng = np.random.default_rng(20261217)
            pick = rng.integers(len(groups), size=(10000, len(groups)))
            delta = np.array([(g[:, -1] - g[:, 0]).sum() for g in groups])[pick].sum(axis=1)
            counts = np.array([len(g) for g in groups])[pick].sum(axis=1)
            interval = np.quantile(delta / counts, (.025, .975)).tolist()
        output[panel] = {
            "common_rows": len(scores), "catalogs": len(groups),
            "positive_brier": dict(zip(sources, scores.mean(axis=0).tolist(), strict=True)),
            "latest_minus_first": float((scores[:, -1] - scores[:, 0]).mean()),
            "paired_catalog_bootstrap95": interval,
        }
    return output
