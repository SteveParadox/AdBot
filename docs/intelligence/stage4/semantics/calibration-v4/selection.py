"""Ablate conditional use of two additional pairs on the scope revision."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

from transfer import ALL, NEWDEV, TRAIN, cases
from frames import collect, queries


EXTRAS = (
    ("p_provider", "c_obtain"), ("p_reverse", "c_provider"), ("p_obtain", "p_reverse"),
    ("p_satisfy", "c_provider"), ("p_reverse", "p_provider"), ("c_self", "c_indirect"),
    ("c_reverse_neutral", "p_provider"),
)


def run(backend, newdev, directory, out, compute):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli
    from report import LABELS, fit, metrics, policy, read_jsonl, softmax

    if membership.POLICY_VERSION != "membership-v3.3":
        raise ValueError("Pair selection compares the fixed scope revision only")
    records = [(p, i, a) for p in ALL for i, a in cases(p, newdev) if i["operation"] == "semantic"]
    pairs, indexes = queries((i for _, i, _ in records), membership, offline_nli)
    cache = {r["key"]: r["score"] for r in map(json.loads, (directory / "probes.jsonl").read_text().splitlines())}
    names = {s.removesuffix("_neutral") for group in EXTRAS for s in group}
    missing = {name: {k: pair for k, pair in pairs[name].items() if k not in cache} for name in sorted(names)}
    if compute:
        collect(missing, offline_nli, compute)
    additional = list(map(json.loads, (compute or directory / "selection-extra.jsonl").read_text().splitlines()))
    if {r["key"] for r in additional} != {k for rows in missing.values() for k in rows}:
        raise ValueError("Incomplete extra probe set")
    cache.update({r["key"]: r["score"] for r in additional})
    print(len(additional), sum(r["tokens"] for r in additional), sum(r["cpu"] for r in additional))
    base = read_jsonl(directory / "scope" / "signals.jsonl")
    costs = read_jsonl(directory / "scope" / "timings.jsonl")
    rows = []
    for panel, item, annotation in records:
        key = item["id"]
        row = {**base[key], **annotation, "panel": panel}
        if "features" in row:
            review = membership.prepare(item)
            f = row["features"]
            if not (review.aligned_category or review.supporting or f["scope_gap"] or f["assertion"]):
                if costs[key]["pairs"] + costs[key]["cache_hits"] > 6:
                    raise ValueError("Additional probes exceed the assessment limit")
                extra = {}
                for name in sorted({s for group in EXTRAS for s in group}):
                    score = cache[indexes[name.removesuffix("_neutral")][key]]
                    if isinstance(score, list):
                        score = score[2 if name.endswith("_neutral") else 1]
                    extra[name] = policy.log_odds(score)
                row["extra"] = extra
        rows.append(row)
    active = [r for r in rows if "features" in r]
    fields = tuple(policy._WEIGHTS)
    detail = fields.index("detail")
    x = np.array([[r["features"][k] for k in fields] for r in active])
    y = np.array([LABELS.index(r["truth"]) for r in active])
    train = np.array([r["panel"] in TRAIN for r in active])
    groups = np.array([r["panel"] for r in active])
    eligible = np.array(["extra" in r for r in active])
    direct = np.maximum(x[:, fields.index("offering")], x[:, fields.index("function")])
    indirect = np.maximum(x[:, fields.index("role_entailment")], x[:, fields.index("suffix_entailment")])
    result = {}
    for group in (*TRAIN, "diagnostic"):
        test = ~train if group == "diagnostic" else groups == group
        keep = train & ~test
        initial = fit(x[keep], y[keep], detail).round(9)
        confidence = softmax(x @ initial[:-1] + initial[-1]).max(axis=1)
        selectors = {
            "all": eligible,
            "marginal": eligible & (confidence < .85),
            "disagreement": eligible & (direct * indirect < 0),
            "related": eligible & (np.maximum(direct, indirect) > -3.5),
        }
        for selector, use in selectors.items():
            for extra in EXTRAS:
                name = "/".join((selector, *extra))
                value = result.setdefault(name, {"additional_pairs": 0, "scores": {}})
                value["additional_pairs"] += 2 * int(np.sum(use & test))
                more = np.array([[r.get("extra", {}).get(k, 0) for k in extra] for r in active])
                features = np.column_stack((x, (more - more[use & keep].mean(axis=0)) * use[:, None]))
                weights = fit(features[keep], y[keep], detail).round(9)
                scores = softmax(features[test] @ weights[:-1] + weights[-1])
                for index, probs in zip(np.flatnonzero(test), scores, strict=True):
                    row = active[index]
                    row[name] = policy.verdict(row["features"], probs, row["audience"], row["category"])
    for field, value in result.items():
        for row in rows:
            if "features" not in row:
                row[field] = row["prediction"]
        for panel in ALL:
            measures = metrics([r for r in rows if r["panel"] == panel], field)
            value["scores"][panel] = {k: measures[k] for k in ("macro_f1", "precision", "utility", "accuracy")}
    out.mkdir(exist_ok=True, parents=True)
    (out / "selection.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    with (out / "selection-predictions.jsonl").open("x") as dest:
        for row in rows:
            data = {"id": row["id"], "votes": [row[k] for k in result]}
            dest.write(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--compute", type=Path)
    args = cli.parse_args()
    run(args.backend, args.newdev, args.results, args.out, args.compute)
