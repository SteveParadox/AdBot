"""Fit and replay the portable trigrams / affine / nearer comparator from recorded evidence."""
from pathlib import Path
import argparse
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from advantage import affine  # noqa: E402
from evaluate import (  # noqa: E402
    LABELS, SOURCE, design, eligible, fit, load, reference, score_inputs, softmax, verdict,
)


def fit_model(source):
    rows, _ = load(SOURCE)
    _, active, _, labels, baseline, folds = reference(rows, "full")
    records = score_inputs(source, ("rr",))["rr"]
    x, columns, valid, tokens = design(active, records, 1, compact=True, ablate=False)
    ((learn, _),) = folds
    train = learn & valid
    w = fit(x[train], labels[train], columns.index("detail")).round(9)
    query, scores = x[:, columns.index("overlap")], x[:, columns.index("direct")]
    lines, support = {}, {}
    for label in LABELS:
        positive = train & (labels == LABELS.index(label))
        support[label] = int(positive.sum())
        if label == "unknown":
            continue
        origin, unit = affine(query[positive], scores[positive], np.array([0., 1.]))
        lines[label] = np.asarray([origin, unit - origin]).round(9).tolist()
    params = {
        "training_counts": support, "expected": lines, "bias": w[-1].tolist(),
        "weights": dict(zip(columns, w[:-1].tolist(), strict=True)),
    }
    results = []
    predictions = softmax(x @ w[:-1] + w[-1])
    for i in np.flatnonzero(valid):
        obs = active[i]
        if query[i] >= .5 or not eligible(obs, baseline[i]):
            continue
        member, other = (lines[key][0] + lines[key][1] * query[i] for key in ("match", "nonmatch"))
        direct = verdict(obs, predictions[i])
        approved = bool(member > other and scores[i] > (member + other) / 2 and direct == "match")
        results.append({
            "id": obs["id"], "tokens": int(tokens[i]), "overlap": query[i], "logit": scores[i],
            "mean_match": member, "mean_nonmatch": other, "nearest_margin": scores[i] - (member + other) / 2,
            "p_member": predictions[i, -1], "direct": direct, "approved": approved,
        })
    return params, results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    coefficients, requests = fit_model(args.source)
    args.output.mkdir(exist_ok=True)
    with (args.output / "coefficients.json").open("x") as f:
        print(json.dumps(coefficients, indent=2, allow_nan=False), file=f)
    with (args.output / "dispatch.jsonl").open("x") as f:
        for r in requests:
            print(json.dumps(r, separators=(",", ":"), allow_nan=False), file=f)
    print(len(requests), "direct checks,", sum(x["approved"] for x in requests), "accepted")
