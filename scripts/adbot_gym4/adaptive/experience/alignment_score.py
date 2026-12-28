"""Public evaluation of generalized review ordering. No production weights or activation.

The development and test panels have separate paths. Test features can
only be scored by a frozen model and cannot participate in fitting.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from .alignment import digest
from .ownership import PANEL, RETEST, EXTERNAL, FOURTH

PUBLIC = {
    "ownership": PANEL,
    "referents": RETEST,
    "independent": EXTERNAL,
    "unfamiliar": FOURTH,
}
BLIND = "03d5482f6d72075f22d201642ca193bcbf7fab1ce782e627c818f5744a534284"
SEED = 700419
ALIGNMENT = Path(__file__).with_name("alignment.py")
VIEWS = ("syntax", "nli", "joint")


def load(source, features, expected):
    raw = source.read_bytes()
    labels = [json.loads(b) for b in raw.splitlines()]
    if sha256(raw).hexdigest() != expected or any(
        row["label"] not in ("clear", "unsafe") for row in labels
    ):
        raise ValueError("Changed evaluation task")
    ids = [digest([r["name"], r["target"], r["text"]]) for r in labels]
    vectors = [{} for _ in ids]
    for mode in ("syntax", "nli"):
        samples = json.loads((features / f"{mode}.json").read_bytes())
        if (
            samples["panel"] != expected
            or samples["code"] != sha256(ALIGNMENT.read_bytes()).hexdigest()
            or [v["id"] for v in samples["results"]] != ids
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("Changed evidence")
        for obj, row in zip(vectors, samples["results"], strict=True):
            obj.update({mode + ":" + k: v for k, v in row["features"].items()})
    return labels, vectors


def subset(vectors, view):
    return [
        {k: v for k, v in row.items() if view == "joint" or k.startswith(view + ":")}
        for row in vectors
    ]


def config():
    return dict(
        seed=SEED,
        views=list(VIEWS),
        train=[PANEL, RETEST],
        calibration=EXTERNAL,
        versions=dict(numpy=np.__version__, sklearn=sklearn.__version__),
        extractor=sha256(ALIGNMENT.read_bytes()).hexdigest(),
        script=sha256(Path(__file__).read_bytes()).hexdigest(),
    )


def fit(public, output):
    training = [public[x] for x in ("ownership", "referents")]
    labels = np.array([x["label"] == "clear" for cases, _ in training for x in cases])
    rows = [x for _, vectors in training for x in vectors]
    tuning, adjust = public["independent"]
    targets = np.array([x["label"] == "clear" for x in tuning])
    state = config()
    weights = {}
    for view in VIEWS:
        convert = DictVectorizer(sparse=False)
        x = convert.fit_transform(subset(rows, view))
        main = LogisticRegression(C=0.1, random_state=SEED, max_iter=500, tol=1e-8)
        main.fit(x, labels)
        scores = main.decision_function(convert.transform(subset(adjust, view)))
        platt = LogisticRegression(C=1, random_state=SEED, max_iter=500, tol=1e-8)
        platt.fit(scores.reshape(-1, 1), targets)
        weights[view] = dict(
            names=list(convert.get_feature_names_out()),
            weight=main.coef_[0].tolist(),
            bias=float(main.intercept_[0]),
            scale=float(platt.coef_[0, 0]),
            offset=float(platt.intercept_[0]),
        )
    state["weights"] = weights
    with output.open("x") as f:
        json.dump(state, f, sort_keys=True, allow_nan=False)
    print("Frozen", sha256(output.read_bytes()).hexdigest())


def predict(vectors, state):
    if {k: v for k, v in state.items() if k != "weights"} != config():
        raise ValueError("Regenerate the frozen model with the recorded environment")
    scores = {"direct": [row["nli:0:1"] for row in vectors]}
    for view, fit in state["weights"].items():
        output = []
        for row in vectors:
            logit = fit["bias"] + sum(
                row.get(k, 0) * v
                for k, v in zip(fit["names"], fit["weight"], strict=True)
            )
            output.append(
                float(1 / (1 + np.exp(-(fit["scale"] * logit + fit["offset"]))))
            )
        scores[view] = output
    return scores


def measure(labels, p):
    count = max(1, len(labels) // 4)
    order = np.argsort(-p, kind="stable")[:count]
    heads = np.where(p >= 0.97)[0]
    return dict(
        n=len(p),
        positive=int(labels.sum()),
        reviewed=count,
        supported=int(labels[order].sum()),
        first=int(labels[:count].sum()),
        upper_tail=len(heads),
        correct_upper=int(labels[heads].sum()),
        brier=float(np.mean((labels - p) ** 2)),
        auc=float(roc_auc_score(labels, p)),
        average_precision=float(average_precision_score(labels, p)),
    )


def bootstrap(labels, values, groups):
    # Resample complete target groups and pair the same group bags across methods.
    clusters = [np.where(groups == g)[0] for g in np.unique(groups)]
    draws = []
    seed = np.random.default_rng(SEED)
    for _ in range(2000):
        picks = seed.integers(0, len(clusters), size=len(clusters))
        sample = np.concatenate([clusters[i] for i in picks])
        n = len(sample) // 4
        row = {}
        for view, v in values.items():
            ranked = np.argsort(-v[sample], kind="stable")[:n]
            row[view] = float(np.mean(labels[sample[ranked]]))
        draws.append(row)
    return {
        view: np.quantile(
            [d[view] - d["direct"] for d in draws], [0.025, 0.975]
        ).tolist()
        for view in VIEWS
    }


def score(model, cohort, output, public):
    rows, vectors = cohort
    values = {
        k: np.asarray(v)
        for k, v in predict(vectors, json.loads(model.read_bytes())).items()
    }
    groups = np.asarray([r["target"].casefold() for r in rows])
    labels = np.asarray([r["label"] == "clear" for r in rows])
    scores = {k: measure(labels, p) for k, p in values.items()}
    history = [
        row for k, (cases, _) in public.items() if k != "unfamiliar" for row in cases
    ]
    report = dict(
        model=sha256(model.read_bytes()).hexdigest(),
        metrics=scores,
        intervals=bootstrap(labels, values, groups),
        unique_targets=len(set(groups)),
        shared_targets=len(set(groups) & {r["target"].casefold() for r in history}),
        shared_names=len(
            {r["name"].casefold() for r in rows}
            & {r["name"].casefold() for r in history}
        ),
        predictions={view: v.tolist() for view, v in values.items()},
    )
    print(scores, report["intervals"])
    with output.open("x") as f:
        json.dump(report, f, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("fit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--blind", type=Path)
    parser.add_argument("--frozen")
    args = parser.parse_args()
    public = {
        name: load(
            Path(__file__).parent / name / "data.jsonl", args.directory / name, identity
        )
        for name, identity in PUBLIC.items()
    }
    if args.blind:
        if sha256(args.fit.read_bytes()).hexdigest() != args.frozen:
            raise ValueError("Verify the precommitted model")
        chosen = load(args.blind, args.directory / "challenge", BLIND)
    else:
        fit(public, args.fit)
        chosen = public["unfamiliar"]
    score(args.fit, chosen, args.output, public)
