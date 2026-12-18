"""Replay public development decisions, independent of the runtime and study runner."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V4 = HERE.parent / "calibration-v4"
sys.path[:0] = [str(V4), str(HERE.parent / "functional-reranking")]
from audit import gate  # noqa: E402
from observations import HISTORICAL  # noqa: E402
from report import LABELS, fit, metrics, policy, read_jsonl, softmax  # noqa: E402
from reranking import FIELDS, correct, training_sets  # noqa: E402
from transfer import ALL, NEWDEV, TRAIN, cases  # noqa: E402

POOLED = ("pooled", "overlap")
TOKENS = (*POOLED, "mean", "minimum", "reverse", "novel")
FEATURES = {
    "cosine": POOLED,
    "token": TOKENS,
    "role": (
        *TOKENS,
        "equivalent",
        "mention",
        "dependent",
        "vs_mention",
        "vs_dependent",
    ),
}
LEVELS = ("full", "panel", "catalog")
MODELS = tuple(json.loads((HERE / "assets.json").read_text()))
TARGET = "11015f2ed3d9f0a63a1f1e7f185f7372a018a094"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(source):
    history = {}
    for version, checksum in HISTORICAL.items():
        path = V4 / "results" / version / "signals.jsonl"
        if digest(path) != checksum:
            raise ValueError("Reference population changed")
        history.update(read_jsonl(path))
    meta = json.loads((source / "resources.json").read_text())
    if (
        meta["ai_provider"] != "disabled"
        or meta["revision"] != TARGET
        or meta["policy"] != "membership-v4.2"
    ):
        raise ValueError("Unexpected revision or classifier configuration")
    signals = read_jsonl(source / "signals.jsonl")
    if history.keys() != signals.keys():
        raise ValueError("Different reference sets")
    rows, exact = [], []
    tasks, catalogs, signatures = {}, {}, {}
    for panel in ALL:
        for item, annotation in cases(panel, NEWDEV):
            key = item["id"]
            entry = signals.pop(key)
            if entry["method"] == "unavailable" or entry["prediction"] not in LABELS:
                raise ValueError("Incomplete reference measurement")
            if item["operation"] != "semantic":
                if entry["prediction"] != annotation["truth"]:
                    raise ValueError("Literal failure")
                exact.append(key)
                continue
            catalog, task = annotation["catalog"], annotation["task"]
            signature = (
                item["name"],
                item["description"],
                item.get("label"),
                tuple(item.get("tags", ())),
            )
            if (
                catalogs.setdefault(catalog, panel) != panel
                or tasks.setdefault(task, catalog) != catalog
                or signatures.setdefault(signature, catalog) != catalog
            ):
                raise ValueError("Catalog leakage")
            rows.append(
                {
                    **entry,
                    **annotation,
                    "original": history[key].get("features"),
                    "panel": panel,
                }
            )
    if signals or len(rows) != 1393 or len(exact) != 129:
        raise ValueError("Exclusions detected")
    manifest = {
        "revision": TARGET,
        "signal_sha256": digest(source / "signals.jsonl"),
        "literal_exact": len(exact),
        "semantic": len(rows),
        "unique_records": len(signatures),
        "catalogs": len(catalogs),
        "objectives": len(tasks),
    }
    return rows, manifest


def alignment(path, model):
    encoded = read_jsonl(path / (model + ".jsonl"))
    costs = json.loads((path / (model + ".json")).read_text())
    total = Counter()
    for item in encoded.values():
        total.update(item["usage"])
        if item["usage"].get("texts", 0) + item["usage"].get("cache_hits", 0) > 5:
            raise ValueError("Unexpected encoder dispatch")
        if item["usage"].get("tokens", 0) > 160 * item["usage"].get("texts", 0):
            raise ValueError("Token budget exceeded")
        values = item["values"]
        if values and (
            set(values) != set(FEATURES["role"])
            or not np.isfinite(list(values.values())).all()
        ):
            raise ValueError("Unverified embedding measure")
    if (
        len(encoded) != costs["n"]
        or total != costs["totals"]
        or costs["model"] != model
    ):
        raise ValueError("Incomplete receipts")
    return encoded, costs["projection_sha256"]


def folds(rows, active, level):
    old = np.array([r["original"] is not None for r in rows])
    historical = np.array(
        [[r["original"][k] for k in FIELDS] for r in rows if r["original"] is not None]
    )
    y = np.array([LABELS.index(r["truth"]) for r in rows])
    current = np.array(
        [[r["features"][k] for k in FIELDS] for r in rows if "features" in r]
    )
    seen = np.zeros(len(current), dtype=int)
    for learn, evaluate, prior in training_sets(rows, level):
        train, test = learn[active], evaluate[active]
        if not test.any():
            continue
        seen[test] += 1
        base = fit(historical[prior[old]], y[prior & old], FIELDS.index("detail")).round(9)
        if level == "full" and not np.allclose(
            base, np.array([*policy._WEIGHTS.values(), policy._BIAS]), rtol=0, atol=1e-8
        ):
            raise ValueError("Reference coefficient mismatch")
        yield train, test, current @ base[:-1] + base[-1]
    if not np.all(seen == 1):
        raise ValueError("Fold assignment failure")


def assemble(rows, level, assets):
    active = np.array(["features" in r for r in rows])
    cases = [r for r in rows if "features" in r]
    core = np.array([[r["features"][k] for k in FIELDS] for r in cases])
    labels = np.array([LABELS.index(r["truth"]) for r in cases])
    blocks = list(folds(rows, active, level))
    raw = np.full((len(core), len(LABELS)), np.nan)
    for train, test, logits in blocks:
        raw[test] = softmax(logits[test])

    def classify(scores):
        predictions = [r["prediction"] for r in rows]
        if not np.isfinite(scores).all():
            raise ValueError("Nonfinite scores")
        for j, obs, prob in zip(np.flatnonzero(active), cases, scores, strict=True):
            predictions[j] = policy.verdict(
                obs["features"], prob, obs["audience"], obs["category"]
            )
        return predictions

    control = classify(raw)
    if level == "full" and control != [r["prediction"] for r in rows]:
        raise ValueError("Observed reference decisions changed")
    yield "control", control
    for model, signals in assets.items():
        extra = [signals[obs["id"]]["values"] for obs in cases]
        eligible = np.array(list(map(bool, extra)))
        for frame, fields in FEATURES.items():
            x = np.array([[values.get(k, 0) for k in fields] for values in extra])
            refit = raw.copy()
            residual = raw.copy()
            for train, test, logits in blocks:
                use = train & eligible
                predict = test & eligible
                if not predict.any():
                    continue
                extended = np.column_stack((core, x))
                w = fit(extended[use], labels[use], FIELDS.index("detail")).round(9)
                refit[predict] = softmax(extended[predict] @ w[:-1] + w[-1])
                adjustment = correct(x[use], labels[use], logits[use], x[predict])
                residual[predict] = softmax(logits[predict] + adjustment)
            first, second = classify(refit), classify(residual)
            # Preserve abstention and high-confidence negative evidence.
            # An override requires both learned treatments and the original
            # admissibility checks. No operation may replace a positive.
            votes = control.copy()
            for i, j in enumerate(np.flatnonzero(active)):
                if (
                    control[j] == "nonmatch"
                    and raw[i, 0] < 0.8
                    and cases[i]["audience"] == "match"
                    and first[j] == second[j] == "match"
                ):
                    votes[j] = "match"
            for variant, values in (
                ("refit", first),
                ("residual", second),
                ("joint", votes),
            ):
                yield ".".join((model, frame, variant)), values


def assess(rows, name, predictions):
    for row, value in zip(rows, predictions, strict=True):
        row["judgment"] = value
    groups = {}
    failures = []
    for key in (*ALL, "training"):
        selected = [
            r
            for r in rows
            if (r["panel"] in TRAIN if key == "training" else r["panel"] == key)
        ]
        scores = metrics(selected, "judgment")
        scores["generic_controls_asserted"] = sum(
            r["truth"] == "nonmatch"
            and r["stratum"] == "generic_control"
            and r["judgment"] == "match"
            for r in selected
        )
        if key in TRAIN:
            verdict = gate(scores)
            failures.extend(
                key + "." + entry for entry in verdict["failed"] + verdict["unverified"]
            )
        if key == "controls" and scores["accuracy"]["correct"] != 72:
            failures.append("controls.error")
        groups[key] = {
            k: v
            for k, v in scores.items()
            if k
            in (
                "precision",
                "utility",
                "coverage",
                "macro_f1",
                "lowest_f1",
                "unknown_recall",
                "accuracy",
                "paraphrase_recall",
                "generic_controls_asserted",
                "catalog_bootstrap95",
                "confusion",
            )
        }
    return {"name": name, "scores": groups, "failures": failures}


def main(source, assets, output):
    rows, manifest = load(source)
    observations = {}
    for model in MODELS:
        records, pin = alignment(assets, model)
        if manifest.setdefault("projection_sha256", pin) != pin:
            raise ValueError("Encoder received different records")
        observations[model] = records
    manifest["estimable"] = sum("features" in r for r in rows)
    if any(len(records) < manifest["estimable"] for records in observations.values()):
        raise ValueError("Missing probe")
    output.mkdir(exist_ok=True)
    grades = {}
    for level in LEVELS:
        results = {}
        for name, predictions in assemble(rows, level, observations):
            assessment = assess(rows, name, predictions)
            results[name] = assessment
            failures = assessment["failures"]
            if name == "control":
                original = predictions
                manifest.setdefault("reference", {})[level] = predictions
            else:
                for panel in ("challenge", "training"):
                    quantities = (
                        ["precision", "paraphrase_recall"]
                        if panel == "training"
                        else ["macro_f1", "precision"]
                    )
                    for metric in quantities:

                        def value(k):
                            v = results[k]["scores"][panel][metric]
                            return v if metric == "macro_f1" else v["rate"]

                        if value(name) < value("control"):
                            failures.append(panel + "." + metric + "_loss")
            assessment["changes"] = [
                (r["id"], b)
                for r, a, b in zip(rows, original, predictions, strict=True)
                if a != b
            ]
        grades[level] = results
        print(
            level,
            "finished",
            len(results),
            "qualified",
            sum(not v["failures"] for v in results.values()),
            flush=True,
        )
    manifest["eligible"] = [
        name
        for name in grades["full"]
        if all(not grades[k][name]["failures"] for k in grades)
    ]
    manifest["runtime_order"] = [r["id"] for r in rows]
    manifest["labels"] = [r["truth"] for r in rows]
    for name, data in (("transfer", grades), ("manifest", manifest)):
        with (output / (name + ".json")).open("x") as dest:
            print(json.dumps(data, separators=(",", ":"), allow_nan=False), file=dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("source", type=Path)
    cli.add_argument("--assets", type=Path, default=HERE / "results")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    main(args.source, args.assets, args.output)
