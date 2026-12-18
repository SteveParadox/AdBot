"""Development comparison of coverage-adjusted ranking checks. No text features are learned."""

import argparse
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import (  # noqa: E402
    ALL, LABELS, LEVELS, MODELS, NEWDEV, SOURCE, cases, design, eligible, fit_extra, grade,
    load, reference, save, score_inputs, verdict,
)
from app.agent.classification import _forms  # noqa: E402
from app.agent.routing import words  # noqa: E402


def unfamiliar(subject, description):
    def vocabulary(text):
        return {min(_forms(w), key=lambda v: (len(v), v)) for w in words(text)}
    query = vocabulary(subject)
    evidence = vocabulary(description)
    return len(query - evidence) > len(query & evidence)


def affine(x, y, sample):
    features = np.column_stack([np.ones_like(x), x])
    coefficients, _, rank, _ = np.linalg.lstsq(features, y, rcond=None)
    if rank != 2:
        raise ValueError("Insufficient spread")
    return coefficients[0] + coefficients[1] * sample


def monotone(x, y, sample):
    """Pool adjacent violators with tied observations weighted by their multiplicity."""
    knots, indices, n = np.unique(x, return_inverse=True, return_counts=True)
    sums = np.bincount(indices, weights=y)
    blocks = []
    for k, (count, total) in enumerate(zip(n, sums, strict=True)):
        start = k
        while blocks and blocks[-1][1] > total / count:
            start, _, previous, weight = blocks.pop()
            total += previous
            count += weight
        blocks.append((start, total / count, total, count))
    means = np.empty(len(knots))
    for i, (start, value, _, _) in enumerate(blocks):
        end = blocks[i + 1][0] if i + 1 < len(blocks) else len(knots)
        means[start:end] = value
    return np.interp(sample, knots, means)


def estimates(x, columns, labels, valid, folds, regression):
    q = x[:, columns.index("overlap")]
    scores = x[:, columns.index("direct")]
    expected = {}
    for label in ("match", "nonmatch"):
        values = np.full(len(x), np.nan)
        for train, test in folds:
            available = valid & train & (labels == LABELS.index(label))
            predict = valid & test
            if not predict.any():
                continue
            values[predict] = regression(q[available], scores[available], q[predict])
        if not np.isfinite(values[valid]).all():
            raise ValueError("Missing lexical estimates")
        expected[label] = values
    return expected["match"], expected["nonmatch"], scores


def proposals(rows, mode, tables):
    original, active, positions, labels, baseline, folds = reference(rows, mode)
    permitted = np.array([eligible(obs, prob) for obs, prob in zip(active, baseline, strict=True)])
    word_gap = {
        item["id"]: unfamiliar(item["subject"], item["description"])
        for release in ALL for item, _ in cases(release, NEWDEV) if item["operation"] == "semantic"
    }
    yield "control", tuple(original), {"pairs": 0, "tokens": 0}
    for model, records in tables.items():
        if model == "ablation":
            continue
        x, columns, valid, tokens = design(active, records, 1, compact=True, ablate=False)
        initial = fit_extra(x, labels, columns, valid, folds)
        approved = np.zeros(len(x), dtype=bool)
        for i in np.flatnonzero(valid & permitted):
            approved[i] = verdict(active[i], initial[i]) == "match"
        routes = {
            "all": valid,
            "terms": np.array([word_gap[item["id"]] for item in active]),
            "trigrams": x[:, columns.index("overlap")] < .5,
        }
        criteria = {"plain": valid}
        for curve in (affine, monotone):
            member, other, score = estimates(x, columns, labels, valid, folds, curve)
            criteria[curve.__name__ + ".above"] = (member > other) & (score > other)
            criteria[curve.__name__ + ".nearer"] = (member > other) & (score > (member + other) / 2)
        for route, enabled in routes.items():
            request = permitted & valid & enabled
            cost = {"pairs": int(request.sum()), "tokens": int(tokens[request].sum())}
            for criterion, corroborated in criteria.items():
                answers = list(original)
                for i in positions[approved & enabled & corroborated]:
                    answers[i] = "match"
                yield f"{model}.{route}.{criterion}", tuple(answers), cost


def main(source, dest, models):
    rows, manifest = load(SOURCE)
    tables = score_inputs(source, models)
    dest.mkdir(exist_ok=True)
    passing = {}
    for mode in LEVELS:
        _, grades = grade(rows, mode, tables, proposals=proposals)
        passing[mode] = [key for key, value in grades.items() if not value["failed"]]
        summary = {}
        for key, value in grades.items():
            # Share grade tables among policies yielding identical predictions.
            code = ",".join(value["accepted"]) or "control"
            summary.setdefault(code, {"failed": value["failed"], "grades": value["grades"],
                                      "unsupported": value["unsupported"], "arms": {}})
            summary[code]["arms"][key] = value["estimated_extra"]
        save(dest / f"{mode}.json", summary)
        print(mode, "qualified", passing[mode], "of", len(grades), flush=True)
    manifest["models"] = models
    manifest["qualified"] = sorted(set.intersection(*(set(v) for v in passing.values())))
    save(dest / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--models", choices=MODELS, nargs="+", default=MODELS)
    args = parser.parse_args()
    main(args.source, args.dest, args.models)
