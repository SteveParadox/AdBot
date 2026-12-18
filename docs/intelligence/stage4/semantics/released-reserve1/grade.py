"""Detached catalog evaluator. Run only in the trusted grader process."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PREDICTIONS = ("match", "nonmatch", "unknown")
MAX_BYTES = 4_000_000
SEED = 970121
DRAWS = 10_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def no_duplicates(pairs):
    row = {}
    for key, value in pairs:
        require(key not in row, "duplicate JSON key")
        row[key] = value
    return row


def parse(raw):
    require(0 < len(raw) <= MAX_BYTES, "invalid JSON size")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_bytes(path):
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    require(0 < len(raw) <= MAX_BYTES, "invalid file size")
    return raw


def names(panel):
    require(panel in {"development", "blind", "reserve"}, "unknown panel")
    return ["PROTOCOL.md", "compose.py", "grade.py", panel + ".txt", panel + ".json", panel + ".annotations.json"]


def open_panel(panel, pin):
    manifest = file_bytes(ROOT / (panel + ".manifest.json"))
    require(digest(manifest) == pin, "manifest identity has changed")
    files = parse(manifest)
    require(set(files) == set(names(panel)), "manifest file set differs")
    data = {}
    for name, expected in files.items():
        content = file_bytes(ROOT / name)
        require(digest(content) == expected, "an input has changed")
        if name.endswith(".json"):
            data[name] = parse(content)
    cases = data[panel + ".json"]
    annotations = data[panel + ".annotations.json"]
    require(len(cases) == len(annotations) and {c["id"] for c in cases} == set(annotations), "panel id mismatch")
    require(all(c["truth"] in PREDICTIONS for c in cases), "invalid reference answer")
    return cases, annotations


def project(cases):
    fields = ("id", "operation", "objective", "subject", "name", "description", "label", "tags",
              "requested_label", "record_type", "target_type")
    return [{key: c[key] for key in fields if key in c} for c in cases]


def attach(cases, annotations, predictions):
    require(type(predictions) is list and len(cases) == len(predictions), "wrong number of predictions")
    seen = set()
    values = {}
    has_confidence = set()
    for p in predictions:
        require(type(p) is dict and set(p) in ({"id", "prediction"}, {"id", "prediction", "confidence"}),
                "invalid prediction keys")
        key = p["id"]
        require(type(key) is str and key in annotations and key not in seen, "unknown or duplicate id")
        require(p["prediction"] in PREDICTIONS, "invalid verdict")
        has_confidence.add("confidence" in p)
        if "confidence" in p:
            score = p["confidence"]
            require(type(score) in (int, float) and 0 <= score <= 1 and math.isfinite(score), "invalid confidence")
        seen.add(key)
        values[key] = p
    require(len(has_confidence) == 1, "incomplete confidence coverage")
    return [dict(**c, **annotations[c["id"]], **{k: v for k, v in values[c["id"]].items() if k != "id"})
            for c in cases]


def group(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return {k: groups[k] for k in sorted(groups)}


def ratio(n, d):
    if not d:
        return {"successes": n, "n": 0, "rate": None, "wilson_95": None}
    p = n / d
    z = 1.95996398454
    mid = p + z * z / (2 * d)
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * d)) / d)
    denom = 1 + z * z / d
    low, high = (max(0.0, (mid - half) / denom), min(1.0, (mid + half) / denom))
    return {"successes": n, "n": d, "rate": p, "wilson_95": [low if n else 0, high if n != d else 1]}


def class_scores(rows, label):
    tp = sum(x["truth"] == label and x["prediction"] == label for x in rows)
    predictions = sum(x["prediction"] == label for x in rows)
    actual = sum(x["truth"] == label for x in rows)
    return {"precision": ratio(tp, predictions), "recall": ratio(tp, actual),
            "f1": 2 * tp / (predictions + actual) if predictions + actual else None}


def active_f1(rows):
    labels = [class_scores(rows, label)["f1"] for label in PREDICTIONS[:2]]
    return statistics.mean(labels) if all(x is not None for x in labels) else None


def overview(rows):
    table = {y: {p: 0 for p in PREDICTIONS} for y in PREDICTIONS}
    for x in rows:
        table[x["truth"]][x["prediction"]] += 1
    decided = sum(table[y][p] for y in PREDICTIONS[:2] for p in PREDICTIONS[:2])
    decidable = sum(sum(table[y].values()) for y in PREDICTIONS[:2])
    useful = sum(table[y][y] for y in PREDICTIONS[:2])
    return {
        "assessments": len(rows), "distinct_records": len({(r["catalog"], r["name"]) for r in rows}),
        "tasks": len({r["task"] for r in rows}), "correct": ratio(useful + table["unknown"]["unknown"], len(rows)),
        "covered": ratio(decided, decidable), "useful": ratio(useful, decidable),
        "balanced_f1": active_f1(rows),
        "classes": {label: class_scores(rows, label) for label in PREDICTIONS}, "truth_by_prediction": table,
    }


def contrast(rows):
    by_id = defaultdict(list)
    for x in rows:
        by_id[(x["catalog"], x["name"])].append(x)
    changed = [g for g in by_id.values() if {"match", "nonmatch"} <= {x["truth"] for x in g}]
    exact = sum(all(x["prediction"] == x["truth"] for x in g) for g in changed)
    return ratio(exact, len(changed))


def accuracy_calibration(rows):
    if not rows or "confidence" not in rows[0]:
        return None
    bins = defaultdict(list)
    for x in rows:
        c = x["confidence"]
        bins[min(9, int(c * 10))].append((c, int(x["truth"] == x["prediction"])))
    summary = []
    for k in sorted(bins):
        group = bins[k]
        hits = sum(y for _, y in group)
        summary.append({"bin": k, "average_confidence": statistics.mean(c for c, _ in group),
                        "accuracy": ratio(hits, len(group))})
    return {
        "brier_correctness": statistics.mean((x["confidence"] - int(x["prediction"] == x["truth"])) ** 2 for x in rows),
        "ece_10": sum(r["accuracy"]["n"] * abs(r["average_confidence"] - r["accuracy"]["rate"]) for r in summary)
        / len(rows), "bins": summary,
    }


def bootstrap(details):
    clusters = defaultdict(list)
    for row in details:
        clusters[row["catalog"]].append(row["balanced_f1"])
    values = [clusters[k] for k in sorted(clusters)]
    rng = random.Random(SEED)
    sample = []
    for _ in range(DRAWS):
        draw = [x for _ in range(len(values)) for x in rng.choice(values)]
        sample.append(sum(draw) / len(draw))
    sample.sort()
    return {"unit": "catalog", "draws": DRAWS, "seed": SEED, "n": len(values),
            "percentile_95": [sample[int(.025 * DRAWS)], sample[int(.975 * DRAWS) - 1]]}


def decision(actual, threshold):
    return {"actual": actual, "minimum": threshold, "passed": actual >= threshold if actual is not None else None}


def grade(rows):
    semantic = [r for r in rows if r["mode"] == "semantic"]
    literal = [r for r in rows if r["mode"] != "semantic"]
    tasks, groups = {}, group(semantic, "task")
    for key, g in groups.items():
        tasks[key] = {"catalog": g[0]["catalog"], "domain": g[0]["domain"], **overview(g)}
    scores = [task["balanced_f1"] for task in tasks.values()]
    require(scores and all(v is not None for v in scores), "undefined per-task F1")
    macro = statistics.mean(scores)
    overall = overview(semantic)
    exact = overview(literal)
    paraphrases = [r for r in semantic if r["stratum"] == "paraphrase"]
    controls = [r for r in semantic if r["stratum"] == "generic_control"]
    avoided = ratio(sum(r["prediction"] != "match" for r in controls), len(controls))
    para_recall = ratio(sum(r["prediction"] == "match" for r in paraphrases), len(paraphrases))
    required = decision(macro, .90)
    diagnostics = {
        "weakest_task": decision(min(scores), .60),
        "match_precision": decision(overall["classes"]["match"]["precision"]["rate"], .95),
        "coverage": decision(overall["covered"]["rate"], .90),
        "utility": decision(overall["useful"]["rate"], .90),
        "paraphrase_recall": decision(para_recall["rate"], .80),
        "appropriate_abstention": decision(overall["classes"]["unknown"]["recall"]["rate"], .75),
        "generic_negatives_not_matched": decision(avoided["rate"], 1.0),
        "exact_operation_accuracy": decision(exact["correct"]["rate"], 1.0),
    }
    return {
        "summary": {
            "primary_semantic_macro_f1": required,
            "catalog_resampling": bootstrap(tasks.values()),
            "positive_class_macro_f1": statistics.mean(t["classes"]["match"]["f1"] for t in tasks.values()),
            "reviewer_diagnostics": diagnostics, "semantic": overall, "literal": exact,
            "paraphrase_recall": para_recall, "negative_controls_not_matched": avoided,
            "contrasts_semantic": contrast(semantic), "contrasts_all_modes": contrast(rows),
            "confidence": accuracy_calibration(semantic),
        },
        "by_task": tasks,
        "by_domain": {k: overview(g) for k, g in group(semantic, "domain").items()},
        "by_mode": {k: overview(g) for k, g in group(rows, "mode").items()},
        "by_stratum": {k: overview(g) for k, g in group(rows, "stratum").items()},
        "errors": [{k: x[k] for k in ("id", "truth", "prediction", "stratum")} for x in rows
                   if x["truth"] != x["prediction"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("project", "score"))
    parser.add_argument("panel", choices=("development", "blind", "reserve"))
    parser.add_argument("manifest_sha256")
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--candidate")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    cases, annotations = open_panel(args.panel, args.manifest_sha256)
    if args.mode == "project":
        result = project(cases)
    else:
        require(args.predictions and re.fullmatch(r"[a-f0-9]{40}", args.candidate or ""), "missing file or revision")
        raw = file_bytes(args.predictions)
        result = {
            "panel": args.panel, "manifest_sha256": args.manifest_sha256, "revision": args.candidate,
            "predictions_sha256": digest(raw), **grade(attach(cases, annotations, parse(raw))),
        }
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, RecursionError):
        sys.exit("Panel or input failed validation. No score was accepted.")
