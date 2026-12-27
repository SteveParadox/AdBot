"""Join forecasts, calibrate on dedicated public data only and run the registered grader."""

import argparse
from collections import Counter
import math
from pathlib import Path

from ....frozen import canonical, digest, parse
from ...challenges import labels
from ...grade import grade, ratio
from ...transfer import material
from ..nli.predict import output, verify

PUBLIC = Path(__file__).resolve().parents[2] / "public"
METHODS = ("request", "statement", "marginal")
TEMPERATURES = tuple(2 ** (n / 8) for n in range(-16, 25))


def classify(read):
    values = read["prob"]
    best = max(values.values())
    return (
        max(values, key=values.get)
        if list(values.values()).count(best) == 1
        else "unknown"
    )


def propose(scores, method):
    if not scores:
        return "unknown", []
    if method in {"request", "statement"}:
        return classify(scores[method]), scores[method]["indices"]
    if method != "marginal":
        raise ValueError("Unknown study")
    decision, refs = propose(scores, "statement")
    if len(refs) < 2:
        return decision, refs
    solo = {i: classify(scores[f"only.{i}"]) for i in refs}
    # Keep the context and withhold an interpretation on incompatible
    # evidence. A passage's independent vote cannot upgrade missing support.
    if len({decision, *solo.values()} - {"unknown"}) > 1:
        return "unknown", refs
    essential = [i for i in refs if classify(scores[f"without.{i}"]) != decision]
    return decision, essential or refs


def scale(raw, temperature):
    exp = {k: v ** (1 / temperature) for k, v in raw.items()}
    return {k: v / sum(exp.values()) for k, v in exp.items()}


def temperature_scale(trials):
    if not trials:
        raise ValueError("Missing calibration")
    return min(
        TEMPERATURES,
        key=lambda t: sum(-math.log(max(1e-12, scale(s, t)[k])) for s, k in trials),
    )


def reliability(trials, temp):
    if not trials:
        return None
    bins = {i: [0, 0, 0.0] for i in range(10)}
    brier = 0
    predictions = []
    for p, key in trials:
        scaled = scale(p, temp)
        brier += sum((v - int(k == key)) ** 2 for k, v in scaled.items())
        confidence = max(scaled.values())
        bucket = bins[min(9, int(10 * confidence))]
        correct = classify({"prob": scaled}) == key
        bucket[0] += 1
        bucket[1] += int(correct)
        bucket[2] += confidence
        predictions.append((confidence, correct))
    curves = {}
    for bound in (0.5, 0.7, 0.8, 0.9, 0.95, 0.97, 0.99):
        accepted = [ok for mass, ok in predictions if mass >= bound]
        curves[str(bound)] = dict(
            retained=ratio(len(accepted), len(trials)),
            wrong=ratio(len(accepted) - sum(accepted), len(accepted)),
        )
    return dict(
        n=len(trials),
        temperature=temp,
        brier=brier / len(trials),
        ece=sum(abs(b - c) for _, b, c in bins.values()) / len(trials),
        curve=curves,
    )


def records(path):
    return [parse(line) for line in path.read_bytes().splitlines()]


def load(project, tag, panel, observations):
    file = project / f"{tag}-{panel}.jsonl"
    manifest = parse(file.with_suffix(".json").read_bytes())
    verify(file, manifest["outputs"])
    if digest("".join(output(r) for r in observations).encode()) != manifest["inputs"]:
        # Public JSONL may have a different property order.
        base = PUBLIC / panel / "inputs.jsonl"
        if not base.is_file() or records(base) != observations:
            raise ValueError("Observation changed")
        verify(base, manifest["inputs"])
    forecasts = records(file)
    if [s["id"] for s in observations] != [r["id"] for r in forecasts]:
        raise ValueError("Observation order changed")
    return forecasts, manifest


def distribution(forecasts, keys):
    return [
        (r["scores"]["statement"]["prob"], k["label"])
        for r, k in zip(forecasts, keys, strict=True)
        if r["scores"]
    ]


def join(forecasts, observations, keys, method):
    submissions = []
    for r in forecasts:
        verdict, refs = propose(r["scores"], method)
        item = dict(elapsed_us=r["elapsed_us"])
        if "error" in r:
            item["error"] = r["error"]
        else:
            item["actual"] = dict(label=verdict, evidence=refs, method=method)
        submissions.append(item)
    report, judged = grade(observations, keys, submissions)
    for summary in [report, *report["by_domain"].values()]:
        # No contradiction detector, evaluator prediction or role task in this study.
        for key in ("contradiction", "roles"):
            summary.pop(key)
    return report, judged


def run(model, root, panel, sha=None):
    if sha:
        source = PUBLIC / panel / "cases.jsonl"
        rows = material(source, sha)
    else:
        rows = records(PUBLIC / panel / "inputs.jsonl")
    cal = PUBLIC / "calibration"
    calib, cfg = load(root, model, "calibration", records(cal / "inputs.jsonl"))
    temp = temperature_scale(distribution(calib, records(cal / "keys.jsonl")))
    preds, meta = load(root, model, panel, rows)
    for key in ("model", "code", "version"):
        if cfg[key] != meta[key]:
            raise ValueError("Incompatible calibration")
    keys = labels(source, sha, rows) if sha else records(PUBLIC / panel / "keys.jsonl")
    metrics = {}
    totals = Counter()
    for p in preds:
        totals.update(p.get("usage", {}))
        totals["errors"] += int("error" in p)
        totals["missing_context"] += int(not p["scores"])
    observed = distribution(preds, keys)
    judged = {}
    for name in METHODS:
        report, judged[name] = join(preds, rows, keys, name)
        metrics[name] = report
        print(
            model,
            panel,
            name,
            report["n"],
            report["correct"]["n"],
            report["correct_with_evidence"]["n"],
            report["macro_f1"],
            report["unsupported_acceptance"]["rate"],
        )
    transitions = {}
    for a, b in zip(METHODS, METHODS[1:]):
        transitions[f"{a}_to_{b}"] = {
            criterion: dict(
                Counter(
                    str(int(x[criterion])) + str(int(y[criterion]))
                    for x, y in zip(judged[a], judged[b], strict=True)
                )
            )
            for criterion in ("exact", "supported")
        }
    print(
        "temperature",
        temp,
        "ECE (raw,calibrated)",
        *[round(reliability(observed, x)["ece"], 4) for x in (1, temp)],
    )
    result = dict(
        metrics=metrics,
        manifest=meta,
        usage=totals,
        changes=transitions,
        calibration_input=cfg["inputs"],
        calibration_predictions=cfg["outputs"],
        original=reliability(observed, 1),
        rescaled=reliability(observed, temp),
    )
    (root / f"grade-{model}-{panel}.json").write_bytes(canonical(result))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("model", choices=["small", "base", "large"])
    cli.add_argument("panel")
    cli.add_argument("--public-digest")
    args = cli.parse_args()
    run(args.model, args.root, args.panel, args.public_digest)
