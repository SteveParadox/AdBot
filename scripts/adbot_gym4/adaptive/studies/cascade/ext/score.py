"""Host-only scoring after checking both frozen runs and all panel forecasts."""

import argparse
from collections import Counter
import os
from pathlib import Path

from scripts.adbot_gym4.adaptive import grade
from scripts.adbot_gym4.adaptive.studies.nli.predict import verify
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.frozen import canonical, digest as sha, parse

from ..assess import calibration, compact, references, usage
from ..infer import PANELS, inputs
from ..policy import records
from .links import ARMS, validate
from .run import signature


def changes(old, new):
    def difference(metric):
        return [
            sum(bool(metric(a)) and not metric(b) for a, b in zip(x, y, strict=True))
            for x, y in ((new, old), (old, new))
        ]

    return dict(
        strict=difference(lambda r: r["supported"]),
        label=difference(lambda r: r["exact"]),
        positives=difference(lambda r: r["label"] == "match" and r["supported"]),
        unsupported=difference(lambda r: r["label"] == "match" and not r["supported"]),
        correct_abstain=difference(lambda r: r["label"] == "unknown" and r["exact"]),
    )


def paths(rows, keys, predictions):
    """Which external citations were reachable? Keep unresolved gaps separate."""
    reach = Counter()
    by_arm = {k: Counter() for k in ARMS}
    for row, key, p in zip(rows, keys, predictions, strict=True):
        foreign = {i for i, s in enumerate(row["passages"]) if row["entity"] != s["subject"]}
        target = {i for i, s in enumerate(row["passages"]) if s["id"] in key["evidence"]}
        known = {b["index"] for b in p["links"]}
        if not p["reused"]:
            reach["routed"] += 1
        if target & foreign:
            reach[key["label"]] += 1
            reach[key["label"] + "_reachable"] += int(target <= known)
        for arm, stats in by_arm.items():
            actual = p["results"][arm].get("actual", {})
            if actual.get("label") not in grade.LABELS[:2]:
                continue
            refs = set(actual["evidence"])
            if not refs & foreign:
                continue
            exact = actual["label"] == key["label"]
            stats["cases"] += 1
            stats["external_refs"] += len(refs & foreign)
            stats["required_external_refs"] += len(refs & foreign & target)
            stats["correct"] += int(exact)
            stats["strict"] += int(exact and refs == target)
            if actual["label"] == "match":
                stats["accepted"] += 1
                stats["wrong_label"] += int(not exact)
                stats["wrong_citations"] += int(exact and refs != target)
    return dict(reach=reach, external=by_arm)


def score(name, previous, run, dest):
    raw = records(inputs(name)[0])
    old = records(previous / f"{name}.pred")
    new = records(run / f"{name}.jsonl")
    answers = {"cascade": [p["results"]["cascade"] for p in old]}
    for r, p, q in zip(raw, old, new, strict=True):
        if r["id"] != p["id"] or p["id"] != q["id"] or set(q["results"]) != set(ARMS):
            raise ValueError("Misaligned results")
        for response in q["results"].values():
            if "actual" in response:
                a = response["actual"]
                validate(observable(r), q["links"], a["evidence"], a["label"], a.get("attribution_gap", ()))
    for arm in ARMS:
        answers[arm] = [p["results"][arm] for p in new]
    rows, keys, commitment = references(name, raw)
    linked = [(p["trace"], k) for p, k in zip(new, keys, strict=True) if not p["reused"]]
    params = parse((run / "fit.json").read_bytes())["params"]
    reliability = calibration(*zip(*linked, strict=True), params) if linked else {}
    metrics, judged = {}, {}
    for arm, submissions in answers.items():
        report, verdicts = grade.grade(rows, keys, submissions)
        judged[arm] = verdicts
        strict = [sum(j["gold"] == x and j["supported"] for j in verdicts) for x in grade.LABELS]
        metrics[arm] = dict(score=report, usage=usage(submissions), strict_by_class=strict)
    (dest / f"{name}.json").write_bytes(canonical(metrics))
    decisions = [[p["id"], [p["results"][arm].get("actual", {}) for arm in ARMS]] for p in new]
    compressed = {k: compact(m) for k, m in metrics.items()}
    print(name, *[(k, v["strict_by_class"], v["unsupported"]) for k, v in compressed.items()], flush=True)
    return dict(
        keys=commitment,
        decisions=sha(canonical(decisions)),
        metrics=compressed,
        paired={k: changes(judged["cascade"], judged[k]) for k in ARMS},
        review_vs_joint=changes(judged["joint"], judged["review"]),
        signed_vs_review=changes(judged["review"], judged["signed"]),
        linked_calibration={k: {m: v[m] for m in ("n", "brier", "ece")} for k, v in reliability.items()},
        **paths(rows, keys, new),
    )


def assess(previous, run, dest):
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    manifest = parse((run / "forecasts.json").read_bytes())
    old = parse((previous / "predictions.json").read_bytes())
    current = signature(previous)
    if manifest["signature"] != current or any(old[k] != current[k] for k in ("policy", "evaluation")):
        raise ValueError("Source or policy drift")
    verify(run / "fit.json", manifest["fit"])
    fit = parse((run / "fit.json").read_bytes())
    if any(fit[k] != manifest[k] for k in ("params", "calibration", "signature")) or fit["panels"]:
        raise ValueError("Fit changed")
    for name in ("calibration", *PANELS):
        expected = manifest["calibration"] if name == "calibration" else manifest["panels"][name]
        path, checksum = inputs(name)
        verify(path, checksum)
        if checksum != expected["inputs"]:
            raise ValueError("Projection changed")
        verify(run / f"{name}.jsonl", expected["outputs"])
        if name != "calibration":
            verify(previous / f"{name}.pred", old["outputs"][name])
    dest.mkdir(exist_ok=False)
    _, keys, _ = references("calibration", records(inputs("calibration")[0]))
    data = [r["trace"] for r in records(run / "calibration.jsonl")]
    dev = calibration(data, keys, fit["params"])
    summary = dict(
        manifest=manifest,
        calibration=dev,
        labels=grade.LABELS,
        results={name: score(name, previous, run, dest) for name in PANELS},
    )
    (dest / "summary.json").write_bytes(canonical(summary) + b"\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("previous", "run", "dest"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    assess(args.previous, args.run, args.dest)
