"""Compare projections under frozen inputs. This code belongs exclusively to the evaluator."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys

import numpy as np

from data import HERE, digest, metadata, projection

sys.path.insert(0, str(HERE.parent / "calibration-v3"))
from report import LABELS, metrics  # noqa: E402

ASSETS = {
    "role": "a150876415327c80daeff35ca6f68f5ed8cf5c24",
    "topic": "b5c6e9da73abc3711f593f705371cdbe9e0fe422",
    "offering": "a51e07b524299e309dd2b88d48b0cfa2bd9ec598",
}
CHANNELS = ("logits", "pool", "head")
PENALTIES = (1e-4, 1e-3, 1e-2, 1e-1)


def features(root, panels, modes):
    info, inputs, costs = [], {}, {}
    for name in panels:
        rows, projected = metadata(name), projection(name)
        assert len(rows) == len(projected)
        info.extend(rows)
        for model in modes:
            path = root / f"frozen-{name}-{model}.npz"
            with np.load(path, allow_pickle=False) as values:
                assert values["asset"].item() == ASSETS[model]
                assert values["mode"].item() == model and values["part"].item() == name
                assert values["digest"].item() == digest(projected)
                idx = values["indices"]
                other = values["unavailable"].astype(int)
                assert sorted([*idx, *other]) == list(range(len(rows)))
                assert len(idx) and values["usage"].shape == (len(idx), 3)
                for layer in CHANNELS:
                    data = values[layer].astype(float)
                    assert len(data) == len(idx) and np.isfinite(data).all()
                    block = np.full((len(rows), data.shape[1]), np.nan)
                    block[idx] = data
                    inputs.setdefault(f"{model}.{layer}", []).append(block)
                latency = sorted(values["usage"][:, 1].tolist())
                costs[path.stem] = {
                    "input_digest": values["digest"].item(), "attempted": len(rows), "unavailable": len(other),
                    "load_wall_cpu_ms": values["load_ms"].tolist(),
                    "tokens_wall_cpu_us": values["usage"].sum(axis=0).tolist(),
                    "median_us": median(latency), "p95_us": latency[math.ceil(.95 * len(latency)) - 1],
                }
    return info, {k: np.concatenate(blocks) for k, blocks in inputs.items()}, costs


def solve(blocks, labels, fit, test):
    """Weighted least squares with a free intercept. No test distribution enters normalization."""
    valid = np.logical_and.reduce([np.isfinite(x).all(axis=1) for x in blocks])
    train = valid & fit
    assert not (fit & test).any() and train.any() and test.any()
    n = int(train.sum())
    design = []
    for data in blocks:
        x = data - data[train].mean(axis=0)
        norm = np.linalg.norm(x[train]) / math.sqrt(n)
        design.append(x / max(norm, 1e-9))
    x = np.concatenate(design, axis=1) / math.sqrt(len(design))
    y = np.eye(3)[labels[train]]
    weight = 1 / np.sqrt(y.mean(axis=0)[labels[train]])
    weight /= weight.mean()
    x -= weight @ x[train] / n
    intercept = weight @ y / n
    w = np.sqrt(weight[:, None] / n)
    a = x[train] * w
    b = (y - intercept) * w
    # Solve on the smaller feature or observation axis. Every emitted
    # predictor reduces to a single linear readout, with no stored records.
    dual = n < a.shape[1]
    gram, target = (a @ a.T, b) if dual else (a.T @ a, a.T @ b)
    active = test & valid
    result = np.full((len(PENALTIES), len(labels)), -1, dtype=int)
    for i, penalty in enumerate(PENALTIES):
        value = np.linalg.solve(gram + penalty * np.eye(len(gram)), target)
        coeff = a.T @ value if dual else value
        scores = x[active] @ coeff + intercept
        assert np.isfinite(scores).all()
        result[i, active] = np.argmax(scores, axis=1)
        result[i, test & ~valid] = LABELS.index("unknown")
    return result[:, test]


def grade(info, selected, answers):
    rows = [dict(info[k], method=LABELS[a]) for k, a in zip(np.flatnonzero(selected), answers, strict=True)]
    assert (answers >= 0).all()
    measured = metrics(rows, "method")
    out = {k: measured[k] for k in ("macro_f1", "catalog_bootstrap95", "lowest_f1", "objectives", "catalogs",
                                   "precision", "coverage", "utility", "paraphrase_recall", "unknown_recall")}
    confusion = Counter((r["truth"], r["method"]) for r in rows)
    out.update(confusion=[[confusion[truth, actual] for actual in LABELS] for truth in LABELS],
               correct=sum(r["truth"] == r["method"] for r in rows),
               unsupported=sum(r["truth"] != "match" == r["method"] for r in rows),
               predictions="".join(str(v) for v in answers))
    return out


def study(root, panels, modes):
    info, data, costs = features(root, panels, modes)
    labels = np.array([LABELS.index(row["truth"]) for row in info])
    source = np.array([row["panel"] for row in info])
    catalogs = np.array([row["catalog"] for row in info])
    short = np.array([row["train"] for row in info])
    long = source == "long"
    extra = source == "supplement"
    assert short.sum() == 1161 and long.sum() == 390
    arms = {k: [x] for k, x in data.items()}
    if len(modes) > 1:
        for layer in CHANNELS:
            arms[f"all.{layer}"] = [data[f"{mode}.{layer}"] for mode in modes]
        arms["all.pooled_and_scores"] = arms["all.pool"] + arms["all.logits"]
    experiments = {
        "short_to_long": (short, long),
        "short_to_controls": (short, ~(short | long | extra)),
        "long_catalogs": (None, long),
    }
    if extra.any():
        experiments.update({
            "short_to_supplement": (short, extra), "supplement_to_long": (extra, long),
            "short_supplement_to_long": (short | extra, long),
        })
    report = {}
    for experiment, (fit, test) in experiments.items():
        print(experiment, int(test.sum()), flush=True, file=sys.stderr)
        panel = {"ids": [info[k]["id"] for k in np.flatnonzero(test)], "results": {}}
        for arm, blocks in arms.items():
            if fit is None:
                all_scores = np.full((len(PENALTIES), len(info)), -1, dtype=int)
                for group in np.unique(catalogs[test]):
                    check = test & (catalogs == group)
                    all_scores[:, check] = solve(blocks, labels, test & ~check, check)
                scores = all_scores[:, test]
            else:
                scores = solve(blocks, labels, fit, test)
            panel["results"][arm] = [grade(info, test, row) for row in scores]
        report[experiment] = panel
    return {"labels": LABELS, "penalties": PENALTIES, "costs": costs, "experiments": report}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--extra", action="store_true")
    cli.add_argument("--modes", nargs="+", default=list(ASSETS), choices=tuple(ASSETS))
    options = cli.parse_args()
    sample = ("general", "supplement") if options.extra else ("general",)
    print(json.dumps(study(options.root, sample, options.modes), allow_nan=False, separators=(",", ":")))
