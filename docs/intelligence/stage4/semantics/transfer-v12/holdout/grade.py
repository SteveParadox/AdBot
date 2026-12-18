"""Offline scorer for a complete ID-to-verdict mapping. No model imports."""
import json
from pathlib import Path
from statistics import mean
import sys

LABELS = ("match", "excluded", "unknown")
PREDICTIONS = (*LABELS, "error")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def score(rows, predictions):
    ids = {r["id"] for r in rows}
    if len(ids) != len(rows) or not isinstance(predictions, dict) or set(predictions) != ids:
        raise ValueError("predictions must contain precisely the panel IDs")
    if not all(value in PREDICTIONS for value in predictions.values()):
        raise ValueError("invalid verdict")
    groups = {}
    confusion = {label: dict.fromkeys(PREDICTIONS, 0) for label in LABELS}
    for row in rows:
        actual, predicted = row["truth"], predictions[row["id"]]
        confusion[actual][predicted] += 1
        groups.setdefault(row["objective"], []).append((actual, predicted))
    per_objective = {}
    for objective, pairs in sorted(groups.items()):
        scores = []
        for label in LABELS:
            true_positives = pairs.count((label, label))
            denominator = sum((actual == label) + (predicted == label) for actual, predicted in pairs)
            scores.append(2 * true_positives / denominator)
        per_objective[objective] = mean(scores)

    def rate(test, keep=lambda r, p: True):
        selection = [(row, predictions[row["id"]]) for row in rows if keep(row, predictions[row["id"]])]
        total = len(selection)
        count = sum(test(r, p) for r, p in selection)
        return {"n": count, "total": total, "rate": count / total if total else None}

    def correct(row, prediction):
        return row["truth"] == prediction

    def determinate(row, prediction):
        return row["truth"] != "unknown"

    return {
        "objective_macro_f1": mean(per_objective.values()),
        "worst_objective_f1": min(per_objective.values()),
        "by_objective_f1": per_objective,
        "confusion": confusion,
        "accuracy": rate(correct),
        "match_precision": rate(correct, lambda r, p: p == "match"),
        "match_recall": rate(correct, lambda r, p: r["truth"] == "match"),
        "unknown_recall": rate(correct, lambda r, p: r["truth"] == "unknown"),
        "determinate_coverage": rate(lambda r, p: p in LABELS[:2], determinate),
        "determinate_correct": rate(correct, determinate),
        "paraphrase_recall": rate(correct, lambda r, p: r["kind"] == "paraphrase"),
        "errors": sum(p == "error" for p in predictions.values()),
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    data = json.loads((root / "rows.json").read_text(encoding="utf-8"))
    answers = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"), object_pairs_hook=unique)
    print(json.dumps(score(data, answers), indent=2, ensure_ascii=False))
