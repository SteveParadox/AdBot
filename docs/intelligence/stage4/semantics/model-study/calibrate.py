"""Leave each independently authored development objective out once, with no text features."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

import numpy as np
from projection import SOURCE_SHA256


HERE = Path(__file__).resolve().parent
LABELS = ["nonmatch", "unknown", "match"]


def features(path, methods):
    payload = json.loads(path.read_text())
    if payload["input_sha"] != SOURCE_SHA256:
        raise ValueError("Incorrect development projection")
    return {r["id"]: [r[key][label] for key, label in methods] for r in payload["output"]}


def fit(x, y):
    weights = np.zeros((x.shape[1], len(LABELS)))
    scale = 1 / (1 + np.linalg.norm(x, 2) ** 2 / len(x))
    balances = 1 / (len(LABELS) * y.mean(axis=0))
    for _ in range(200):
        logits = x @ weights
        scores = np.exp(logits - logits.max(axis=1, keepdims=True))
        error = (scores / scores.sum(axis=1, keepdims=True) - y) * (y @ balances)[:, None]
        grad = x.T @ error / len(x)
        grad[:-1] += 0.045 * weights[:-1]
        weights -= scale * grad
    return weights


def evaluate(rows, vectors):
    matrix = np.array([vectors[r["id"]] for r in rows])
    objectives = np.array([r["subject"] for r in rows])
    truth = np.array([r["truth"] for r in rows])
    y = np.eye(len(LABELS))[[LABELS.index(t) for t in truth]]
    predictions = np.empty_like(truth)
    by_objective = {}
    for subject in sorted(set(objectives)):
        test = objectives == subject
        train = matrix[~test]
        normalized = (matrix - train.mean(0)) / train.std(0).clip(min=0.05)
        x = np.column_stack([normalized, np.ones(len(matrix))])
        logits = x[test] @ fit(x[~test], y[~test])
        predictions[test] = np.asarray(LABELS)[logits.argmax(axis=1)]
        values = []
        for label in ["match", "nonmatch"]:
            true = test & (truth == label)
            guessed = test & (predictions == label)
            values.append(2 * np.sum(true & guessed) / (true.sum() + guessed.sum()))
        by_objective[subject] = mean(values)
    known = truth != "unknown"
    decided = predictions != "unknown"
    matched = predictions == "match"
    return {
        "objective_balanced_macro_f1": mean(by_objective.values()),
        "minimum_objective_f1": min(by_objective.values()),
        "match_precision": float((truth[matched] == "match").mean()) if matched.any() else None,
        "coverage": float(decided[known].mean()),
        "utility": float((predictions[known] == truth[known]).mean()),
        "unknown_recall": float((~decided[~known]).mean()),
        "by_objective": by_objective,
        "predictions": {r["id"]: p for r, p in zip(rows, predictions, strict=True)},
    }


def compare(path):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Unexpected development dataset")
    rows = [r for r in json.loads(raw) if r["operation"] == "semantic"]
    primary = features(HERE / "modernlarge.json", [("example", "entailment"), ("direct", "entailment")])
    secondary = features(HERE / "debx.json", [
        ("role", "neutral"), ("role", "contradiction"),
        ("related", "neutral"), ("related", "contradiction"),
    ])
    return {
        "development_sha": SOURCE_SHA256,
        "modernlarge": evaluate(rows, primary),
        "modernlarge_and_debx": evaluate(rows, {k: v + secondary[k] for k, v in primary.items()}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("development", type=Path)
    print(json.dumps(compare(parser.parse_args().development), indent=2, allow_nan=False))
