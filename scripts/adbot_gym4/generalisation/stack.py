"""Controlled comparison on the same reduced training subset. Research use only."""

import json
import os
from pathlib import Path
import sys
import warnings
import numpy as np
from decision import LABELS, fit, logits, load_features, predict, probabilities
from material import SPLITS, binding, records


def extra(rows, folder):
    meta = folder / "contextual.log"
    if meta.exists() and json.loads(meta.read_text().splitlines()[-1]).get(
        "binding"
    ) == binding(rows, "modernbert"):
        pass
    elif not meta.exists() and os.getenv("ADBOT_GYM_ALLOW_UNBOUND") == "1":
        warnings.warn(
            "Unbound legacy ModernBERT scores. Order and revision unverifiable.",
            RuntimeWarning,
        )
    else:
        raise ValueError("Missing or invalid ModernBERT manifest")
    scores = [
        json.loads(line)
        for line in (folder / "contextual.jsonl").read_text().splitlines()
    ]
    s = np.array([r["score"] for r in scores])
    if len(s) != len(rows) or not np.all((s >= 0) & (s <= 1)):
        raise ValueError("Invalid scores")
    s = s.clip(1e-6, 1 - 1e-6)
    return np.c_[s, np.log(s) - np.log1p(-s)], [r["us"] for r in scores]


def apply(items, features, nli, rank, model, times, name):
    for row, cost in zip(
        predict(items, features, model, nli, rank), times, strict=True
    ):
        row["elapsed_us"] += cost
        row["method"] = name
        yield row


def comparisons(folder, output):
    parts = {k: records(k) for k in SPLITS}
    rows = sum(parts.values(), [])
    full, nli, rank = load_features(rows, folder)
    total = len(parts["training"])
    indices = list(range(0, total, 4)) + list(range(total, len(rows)))
    parts["training"] = parts["training"][::4]
    rows = sum(parts.values(), [])
    x = full[indices]
    nli, rank = ([data[i] for i in indices] for data in (nli, rank))
    additions, times = extra(rows, folder)
    train = len(parts["training"])
    start = train + len(parts["development"])
    end = start + len(parts["calibration"])
    labels = np.eye(3)[[LABELS.index(t["truth"]) for t in rows[:end]]]
    for key, features, us in (
        ("small", x, [0] * len(rows)),
        ("stack", np.c_[x, additions], times),
    ):
        model = fit(features[:train], labels[:train])
        scores = logits(features[start:end], model)

        def loss(t):
            return -float(
                (np.log(probabilities(scores / t)) * labels[start:end]).sum()
                / len(scores)
            )

        model["temperature"] = min([i / 100 for i in range(50, 301)], key=loss)
        print(
            key,
            train,
            "temperature",
            model["temperature"],
            "NLL",
            loss(1),
            loss(model["temperature"]),
        )
        (output / (key + ".json")).write_text(json.dumps(model, sort_keys=True) + "\n")
        i = train
        for part in ("development", "calibration", "validation"):
            batch = slice(i, i + len(parts[part]))
            predictions = list(
                apply(
                    parts[part],
                    features[batch],
                    nli[batch],
                    rank[batch],
                    model,
                    us[batch],
                    key,
                )
            )
            (output / f"{key}-{part}.json").write_text(
                json.dumps(dict(rows=predictions)) + "\n"
            )
            i = batch.stop


def external(folder, models):
    rows = records(folder / "all.jsonl")
    x, nli, rank = load_features(rows, folder)
    additions, times = extra(rows, folder)
    for key, features, us in (
        ("parameters", x, [0] * len(rows)),
        ("small", x, [0] * len(rows)),
        ("stack", np.c_[x, additions], times),
    ):
        model = json.loads((models / (key + ".json")).read_text())
        predictions = list(apply(rows, features, nli, rank, model, us, key))
        (folder / f"probe-{key}.json").write_text(
            json.dumps(dict(rows=predictions)) + "\n"
        )


if __name__ == "__main__":
    mode, folder, models = sys.argv[1:]
    {"fit": comparisons, "score": external}[mode](Path(folder), Path(models))
