"""Blind review ranking metrics for external catalogs.

Run with evaluator modules on PYTHONPATH and a directory of freshly bound
deberta.json, reranker.json, contextual.jsonl and contextual.log features.
Usage: python grade_catalog.py catalog.jsonl feature_directory report.json
The graded input must be in original feature order. Scorers receive no targets.
"""

from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import mean
import sys

from material import binding, payload, payload_digest
import review

SEED = 82483
DRAWS = 2000
ARMS = ("shuffled", "lexical", "reranker", "pair", "context")
METRICS = ("recall_at_3", "precision_at_3", "recall_at_5", "reciprocal_rank")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def data(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def bound_features(observations, folder):
    arrays = {}
    bindings = {}
    for model in ("deberta", "reranker", "modernbert"):
        if model == "modernbert":
            meta = json.loads((folder / "contextual.log").read_text().splitlines()[-1])
            values = [r["score"] for r in data(folder / "contextual.jsonl")]
            if not all(
                isinstance(x, (int, float)) and math.isfinite(x) and 0 <= x <= 1
                for x in values
            ):
                raise ValueError("Invalid contextual values")
        else:
            meta = json.loads((folder / (model + ".json")).read_text())
            if meta["model"] != model:
                raise ValueError("Unexpected model")
            values = [r["output"] for r in meta["rows"]]
            if model == "reranker":
                valid = all(len(x) == 1 and math.isfinite(x[0]) for x in values)
            else:
                valid = all(
                    len(x) == 3
                    and all(len(y) == 3 and all(math.isfinite(z) for z in y) for y in x)
                    for x in values
                )
            if not valid:
                raise ValueError("Unexpected pair features")
        if meta["binding"] != binding(observations, model) or len(values) != len(
            observations
        ):
            raise ValueError("Ordered feature binding failed")
        arrays[model] = values
        bindings[model] = meta["binding"]
    return arrays, bindings


def rank(rows, nli, rerank, extra):
    if not all(r == payload(r) for r in rows):
        raise ValueError("Unexpected private metadata")
    scores = {
        "shuffled": [0.0] * len(rows),
        "lexical": list(review.lexical(rows)),
        "reranker": [v[0] for v in rerank],
        "pair": review.learned(rows, nli, rerank),
        "context": review.learned(rows, nli, rerank, extra),
    }
    return {a: review.permutations(rows, v) for a, v in scores.items()}


def grade(order, truth):
    if sorted(order) != list(range(len(truth))) or len(truth) < 5 or not sum(truth):
        raise ValueError("Invalid ranking or undefined denominator")
    hit = [truth[i] for i in order]
    return dict(
        zip(
            METRICS,
            [
                sum(hit[:3]) / sum(hit),
                sum(hit[:3]) / 3,
                sum(hit[:5]) / sum(hit),
                1 / (1 + hit.index(True)),
            ],
        )
    )


def interval(values, draws):
    samples = sorted(sum(values[i] for i in draw) / len(values) for draw in draws)
    return dict(
        mean=mean(values),
        bootstrap95=[
            samples[int(DRAWS * 0.025)],
            samples[math.ceil(DRAWS * 0.975) - 1],
        ],
    )


def aggregate(catalogs):
    rng = random.Random(SEED)
    n = len(catalogs)
    draws = [rng.choices(range(n), k=n) for _ in range(DRAWS)]
    totals = {
        a: {k: interval([c[a][k] for c in catalogs], draws) for k in METRICS}
        for a in ARMS
    }
    paired = {}
    for i, a in enumerate(ARMS):
        for b in ARMS[:i]:
            delta = {}
            for k in METRICS:
                vec = [c[a][k] - c[b][k] for c in catalogs]
                delta[k] = dict(
                    **interval(vec, draws),
                    wins=sum(v > 0 for v in vec),
                    ties=sum(v == 0 for v in vec),
                    losses=sum(v < 0 for v in vec),
                )
            paired[a + "_minus_" + b] = delta
    return totals, paired


def report(source, features):
    rows = data(source)
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Missing data or duplicate IDs")
    observations = list(map(payload, rows))
    arrays, bindings = bound_features(observations, features)
    catalogs = defaultdict(list)
    for i, row in enumerate(rows):
        catalogs[row["catalog"]].append(i)
    graded = []
    rng = random.Random(SEED)
    for indices in catalogs.values():
        rng.shuffle(indices)
        batch = [observations[i] for i in indices]
        if len({(r["subject"], r["objective"]) for r in batch}) != 1:
            raise ValueError("Mixed catalog goals")
        orders = rank(
            batch,
            *[
                [arrays[key][i] for i in indices]
                for key in ("deberta", "reranker", "modernbert")
            ],
        )
        if not all(
            rows[i]["truth"] in ("match", "nonmatch", "unknown") for i in indices
        ):
            raise ValueError("Invalid reference")
        truth = [rows[i]["truth"] == "match" for i in indices]
        graded.append({a: grade(order, truth) for a, order in orders.items()})
    totals, paired = aggregate(graded)
    manifest = dict(
        input_sha256=digest(source),
        ordered_payload_sha256=payload_digest(observations),
        feature_bindings=bindings,
        parameter_sha256=review.DIGEST,
        evaluator_sha256=digest(Path(review.__file__)),
        grader_sha256=digest(Path(__file__)),
        records=len(rows),
        catalogs=len(graded),
        shuffle_seed=SEED,
        bootstrap_seed=SEED,
        bootstrap_draws=DRAWS,
        primary="recall_at_3",
    )
    return dict(
        manifest=manifest, means=totals, paired=paired, anonymous_catalogs=graded
    )


if __name__ == "__main__":
    source, features, dest = map(Path, sys.argv[1:])
    dest.write_text(
        json.dumps(report(source, features), indent=2, sort_keys=True, allow_nan=False)
        + "\n"
    )
