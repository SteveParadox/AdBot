"""Offline research only. Model selection and grading never run inside AdBot."""

import json
from pathlib import Path
import re
import os
import warnings
import sys
import numpy as np
from material import payload, records, SPLITS, binding

LABELS = ["match", "nonmatch", "unknown"]


def words(value):
    return {x.rstrip("s") for x in re.findall(r"[a-z0-9]+", value.lower()) if len(x) > 3}


def features(item, nli, rerank):
    # No names, domain tokens, catalog IDs, author strata, or specific domain terms.
    a = np.array(nli).clip(1e-6, 1 - 1e-6)
    text = item["description"].casefold().replace("’", "'")
    topic, question, body = (words(item[k]) for k in ("subject", "objective", "description"))
    conditions = question - topic
    overlap = [len(v & body) / max(len(v), 1) for v in (topic, conditions, question)]
    cues = [
        r"\b(?:not|cannot|never|without|no|only|instead|except)\b|n't\b",
        r"\b(?:could|may|might|depends?|vary|varies|unclear|unknown|ask|details?|contact|inquire|confirm)\b|\?",
        r"\b(?:they|others?|another|partners?|recommends?|refers?|third party|customers?|clients?|courses?|classes?)\b",
        r"\b(?:will|future|planning|planned|formerly|once|until|previously|discontinued|used to)\b",
    ]
    flags = [float(bool(re.search(pattern, text))) for pattern in cues]
    z = np.r_[a.flatten(), (np.log(a) - np.log1p(-a)).flatten(), rerank, overlap, flags]
    return np.r_[z, np.outer(a.flatten(), [rerank[0], *overlap, *flags]).flatten()]


def probabilities(logits):
    p = np.exp(logits - logits.max(axis=1, keepdims=True))
    return p / p.sum(axis=1, keepdims=True)


def fit(x, y):
    center = x.mean(axis=0)
    scale = np.maximum(x.std(axis=0), 0.01)
    a = np.c_[np.ones(len(x)), (x - center) / scale]
    weights = np.zeros((a.shape[1], 3))
    for _ in range(1200):
        grad = a.T @ (probabilities(a @ weights) - y) / len(y)
        grad[1:] += 0.01 * weights[1:]
        weights -= 0.07 * grad
    return dict(center=center.tolist(), scale=scale.tolist(), weights=weights.tolist())


def logits(x, model):
    return np.c_[np.ones(len(x)), (x - model["center"]) / model["scale"]] @ model["weights"]


def load_features(items, folder):
    def read(model):
        trial = json.loads((Path(folder) / (model + ".json")).read_text())
        if trial.get("model") != model:
            raise ValueError("Unexpected model file")
        if "binding" not in trial and os.getenv("ADBOT_GYM_ALLOW_UNBOUND") == "1":
            warnings.warn("Unbound legacy scores. Order and revision unverifiable.", RuntimeWarning, stacklevel=2)
        elif trial.get("binding") != binding(items, model):
            raise ValueError("Unbound or mismatched feature payload")
        for row in trial["rows"]:
            values = np.asarray(row["output"], dtype=float)
            if values.shape != ((3, 3) if model == "deberta" else (1,)) or not np.isfinite(values).all():
                raise ValueError("Unexpected feature tensor")
        return trial["rows"]

    nli, ranker = read("deberta"), read("reranker")
    matrix = [features(payload(item), n["output"], r["output"]) for item, n, r in zip(items, nli, ranker, strict=True)]
    return np.array(matrix), nli, ranker


def predict(items, x, model, nli, ranker):
    probabilities_ = probabilities(logits(x, model) / model["temperature"])
    for item, probs, n, r in zip(items, probabilities_, nli, ranker, strict=True):
        label = LABELS[int(np.argmax(probs))]
        yield dict(
            id=item["id"],
            prediction=label,
            method="local_pair_probe",
            evidence=item["description"] if label != "unknown" else "",
            probabilities=probs.tolist(),
            elapsed_us=n["us"] + r["us"],
        )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    panels = {k: records(k) for k in SPLITS}
    rows = sum(panels.values(), [])
    x, nli, ranker = load_features(rows, folder)
    train = len(panels["training"])
    start = train + len(panels["development"])
    end = start + len(panels["calibration"])
    # A temperature is learned only on the disjoint calibration material.
    # Deployment decisions would require a separate acceptance review.
    y = np.eye(3)[[LABELS.index(t["truth"]) for t in rows[:end]]]
    model = fit(x[:train], y[:train])
    scores = logits(x[start:end], model)

    def loss(t):
        return -float((np.log(probabilities(scores / t)) * y[start:end]).sum() / len(scores))

    model["temperature"] = min([i / 100 for i in range(50, 301)], key=loss)
    print("Calibration NLL", loss(1), loss(model["temperature"]))
    (folder / "parameters.json").write_text(json.dumps(model, sort_keys=True) + "\n")
    for key in ["development", "validation", "calibration"]:
        i = sum(len(panels[k]) for k in list(panels)[: list(panels).index(key)])
        subset = slice(i, i + len(panels[key]))
        predictions = list(predict(panels[key], x[subset], model, nli[subset], ranker[subset]))
        (folder / f"local-{key}.json").write_text(json.dumps(dict(rows=predictions)) + "\n")
