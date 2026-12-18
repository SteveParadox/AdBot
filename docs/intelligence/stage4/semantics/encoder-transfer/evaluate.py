"""Reproduce full and grouped reference fits before applying supplemental review."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "alignment-study")]
from probes import MODELS, SOURCE, checksum, overlap, receipts  # noqa: E402
from transfer_alignment import (  # noqa: E402
    ALL, FIELDS, LABELS, LEVELS, NEWDEV, TRAIN, cases,
    fit, gate, load, metrics, policy, read_jsonl, softmax, training_sets,
)

PROJECTION = "1db1cafd6b7ee543da0295d880e672cfb1f7463585ba75d82294554d1de61b9e"


def verify(path, name, budget, expected):
    meta = json.loads((path / f"{name}.json").read_text())
    raw = path / f"{name}.jsonl"
    if (checksum(raw) != meta["results_sha256"] or meta["model"] != name or meta["n"] != len(budget)
            or meta["projection_sha256"] != PROJECTION or meta["input_limit"] != 160):
        raise ValueError("Model or projection changed")
    table = read_jsonl(raw)
    if table.keys() != budget.keys():
        raise ValueError("Pair projection mismatch")
    tally = Counter()
    for key, row in table.items():
        size = len(row["values"])
        if (size > budget[key] or row["overlap"] != expected[key]
                or any(not np.isfinite(score) or not 1 <= tokens <= 160 for score, tokens in row["values"])):
            raise ValueError("Invalid score or pair budget")
        tally.update(pairs=size, tokens=sum(t for s, t in row["values"]), skipped=budget[key] - size)
    if meta["totals"] != tally:
        raise ValueError("Pair accounting mismatch")
    return table


def score_inputs(path, models):
    budget = receipts()
    similarity = {}
    for release in ALL:
        for row, _ in cases(release, NEWDEV):
            if (key := row["id"]) in budget:
                similarity[key] = overlap(row["subject"], row["description"])
    if similarity.keys() != budget.keys():
        raise ValueError("Missing original item")
    ablation = {key: {"overlap": value, "values": [(0., 0)] * budget[key]} for key, value in similarity.items()}
    return {"ablation": ablation, **{name: verify(path, name, budget, similarity) for name in models}}


def reference(rows, mode):
    mask = np.array(["features" in r for r in rows])
    old = np.array([r["original"] is not None for r in rows])
    y = np.array([LABELS.index(r["truth"]) for r in rows])
    current = np.array([[r["features"][k] for k in FIELDS] for r in rows if "features" in r])
    before = np.array([[r["original"][k] for k in FIELDS] for r in rows if r["original"] is not None])
    baseline = np.full((len(current), len(LABELS)), np.nan)
    folds = []
    for learn, evaluate, prior in training_sets(rows, mode):
        train, test = learn[mask], evaluate[mask]
        if not test.any():
            continue
        if mode != "full" and (np.any(learn & evaluate) or np.any(prior & evaluate)):
            raise ValueError("Overlapping folds")
        if np.isfinite(baseline[test]).any():
            raise ValueError("Duplicate prediction")
        keep = prior[old]
        w = fit(before[keep], y[old][keep], FIELDS.index("detail")).round(9)
        if mode == "full" and not np.allclose(w, [*policy._WEIGHTS.values(), policy._BIAS], rtol=0, atol=1e-8):
            raise ValueError("Deployment coefficients changed")
        baseline[test] = softmax(current[test] @ w[:-1] + w[-1])
        folds.append((train, test))
    if not np.isfinite(baseline).all():
        raise ValueError("Missing baseline prediction")
    positions = np.flatnonzero(mask)
    active = [rows[i] for i in positions]
    original = [r["prediction"] for r in rows]
    for i, row, scores in zip(positions, active, baseline, strict=True):
        original[i] = verdict(row, scores)
        if mode == "full" and original[i] != row["prediction"]:
            raise ValueError("Full reference did not reproduce")
    return original, active, positions, y[mask], baseline, folds


def verdict(obs, scores):
    return policy.verdict(obs["features"], scores, obs["audience"], obs["category"])


def eligible(obs, scores):
    f = obs["features"]
    if (verdict(obs, scores) == "match" or scores[1] >= .55 or obs["audience"] != "match"
            or f.get("missing_recipient") or f.get("denial") or f.get("limited_claim") or "detail_offering" in f):
        return False
    # Even a perfectly confident expert cannot override an identity or function veto.
    return verdict(obs, (0., 0., 1.)) == "match"


def design(active, observations, calls, compact, ablate):
    matrix, available, tokens = [], [], []
    names = FIELDS[:6] + ("identity", "use", "minimum", "maximum") if compact else FIELDS
    if not ablate:
        names += ("direct", "novel")
        if calls == 2:
            names += ("contrast", "margin")
    names += ("overlap",)
    limit = policy.log_odds(.998)
    for obs in active:
        record = observations.get(obs["id"])
        present = record and len(record["values"]) >= calls
        available.append(bool(present))
        if not present:
            matrix.append(np.zeros(len(names)))
            tokens.append(0)
            continue
        values = record["values"][:calls]
        tokens.append(sum(t for _, t in values))
        logits = [max(-limit, min(limit, score)) for score, _ in values]
        features = obs["features"]
        identity = max(features["offering"], features["role_entailment"])
        use = max(features["function"], features["suffix_entailment"])
        data = {**features, "identity": identity, "use": use, "minimum": min(identity, use), "maximum": max(identity, use),
                "direct": logits[0], "overlap": record["overlap"], "novel": logits[0] * (1. - record["overlap"])}
        if calls == 2:
            data.update(contrast=logits[1], margin=logits[0] - logits[1])
        matrix.append([data[key] for key in names])
    return np.array(matrix), names, np.array(available), np.array(tokens)


def fit_extra(x, labels, columns, available, folds):
    result = np.full((len(x), len(LABELS)), np.nan)
    for train, test in folds:
        predict = test & available
        if not predict.any():
            continue
        use = train & available
        if len(set(labels[use])) != len(LABELS):
            raise ValueError("Missing class in fit")
        weights = fit(x[use], labels[use], columns.index("detail")).round(9)
        result[predict] = softmax(x[predict] @ weights[:-1] + weights[-1])
    if not np.isfinite(result[available]).all():
        raise ValueError("Missing expert prediction")
    return result


def decisions(rows, mode, tables):
    original, active, positions, labels, baseline, folds = reference(rows, mode)
    candidates = np.array([eligible(obs, prob) for obs, prob in zip(active, baseline, strict=True)])
    yield "control", tuple(original), {"pairs": 0, "tokens": 0}
    for model, records in tables.items():
        ablation = model == "ablation"
        for count, variant in ((1, "direct"), (2, "contrast")):
            approvals = {}
            for name in ("augmented", "compact"):
                x, fields, valid, tokens = design(active, records, count, name == "compact", ablation)
                scores = fit_extra(x, labels, fields, valid, folds)
                need = candidates & valid
                approvals[name] = {
                    int(positions[i]) for i in np.flatnonzero(need) if verdict(active[i], scores[i]) == "match"
                }
            approvals["joint"] = approvals["augmented"] & approvals["compact"]
            cost = {"pairs": int(need.sum()) * count, "tokens": int(tokens[need].sum())}
            if ablation:
                cost = {"pairs": 0, "tokens": 0}
            for name, accepted in approvals.items():
                votes = list(original)
                for i in accepted:
                    votes[i] = "match"
                yield ".".join((model, variant, name)), tuple(votes), cost


def performance(rows, answers):
    for obs, vote in zip(rows, answers, strict=True):
        obs["vote"] = vote
    grades, missed = {}, []
    for key in (*ALL, "training", "pooled"):
        group = [r for r in rows if key == "pooled" or (r["panel"] in TRAIN if key == "training" else r["panel"] == key)]
        stats = metrics(group, "vote")
        stats["generic_controls_asserted"] = sum(
            r["truth"] == "nonmatch" and r["stratum"] == "generic_control" and r["vote"] == "match"
            for r in group
        )
        if key in TRAIN:
            verdicts = gate(stats)
            missed.extend(f"{key}.{v}" for v in verdicts["failed"] + verdicts["unverified"])
        if key == "controls" and stats["accuracy"]["correct"] != 72:
            missed.append("companion")
        # Exact receipts and per-row verdicts allow full regeneration, including intervals.
        grades[key] = {k: v for k, v in stats.items() if k in (
            "macro_f1", "lowest_f1", "precision", "coverage", "utility", "paraphrase_recall",
            "unknown_recall", "generic_controls_asserted", "accuracy", "catalog_bootstrap95"
        )}
    return grades, tuple(missed)


def grade(rows, mode, tables, *, proposals=decisions):
    cache, summary = {}, {}
    for key, votes, cost in proposals(rows, mode, tables):
        if votes not in cache:
            cache[votes] = performance(rows, votes)
        stats, initial = cache[votes]
        failures = list(initial)
        if key == "control":
            reference_votes, comparison = votes, stats["challenge"]
        changes = [r for r, before, after in zip(rows, reference_votes, votes, strict=True) if before != after]
        incorrect = [r for r in changes if r["truth"] != "match"]
        if incorrect:
            failures.append("new_unsupported_positive")
        if stats["challenge"]["macro_f1"] < comparison["macro_f1"]:
            failures.append("challenge.macro_f1")
        if stats["challenge"]["precision"]["rate"] < comparison["precision"]["rate"]:
            failures.append("challenge.precision")
        summary[key] = {"estimated_extra": cost, "accepted": [r["id"] for r in changes],
                        "unsupported": [r["id"] for r in incorrect], "failed": failures, "grades": stats}
    return reference_votes, summary


def save(path, data):
    with path.open("x") as out:
        print(json.dumps(data, separators=(",", ":"), allow_nan=False), file=out)


def main(source, dest, models):
    dest.mkdir(exist_ok=True)
    rows, manifest = load(SOURCE)
    manifest.update(projection_sha256=PROJECTION, models=models)
    tables = score_inputs(source, models)
    passes, references = {}, {}
    for mode in LEVELS:
        references[mode], scores = grade(rows, mode, tables)
        passes[mode] = [name for name, arm in scores.items() if not arm["failed"]]
        save(dest / f"{mode}.json", scores)
        print(mode, "qualified", passes[mode], "of", len(scores), flush=True)
    manifest["qualified"] = sorted(set.intersection(*(set(x) for x in passes.values())))
    historical = read_jsonl(HERE.parent / "attachment/results/predictions.jsonl")
    with (dest / "reference.jsonl").open("x") as out:
        for i, row in enumerate(rows):
            record = {k: row[k] for k in ("id", "panel", "task", "catalog", "truth", "stratum")}
            record["reference"] = {k: answers[i] for k, answers in references.items()}
            previous = historical[row["id"]]
            if any(v != previous[k] for k, v in record.items() if k != "reference"):
                raise ValueError("Reference identity changed")
            for mode, vote in record["reference"].items():
                key = "candidate" if mode == "full" else "candidate_held_" + mode
                if previous[key] != vote:
                    raise ValueError("Original grouped predictions changed")
            print(json.dumps(record, separators=(",", ":")), file=out)
    save(dest / "manifest.json", manifest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--models", nargs="+", choices=MODELS, default=MODELS)
    args = cli.parse_args()
    main(args.source, args.dest, args.models)
