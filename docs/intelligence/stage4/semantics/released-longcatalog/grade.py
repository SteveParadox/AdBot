"""Private offline projection and grading for one frozen development panel."""
import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {"PROTOCOL.md", "cards.txt", "compose.py", "grade.py", "project.py", "exercise.py",
         "development.json", "development.annotations.json"}
VISIBLE = ("id", "operation", "objective", "subject", "name", "description", "label", "tags",
           "requested_label", "record_type", "target_type")
VERDICTS = ("match", "nonmatch", "unknown")
CERTAIN = VERDICTS[:2]
LIMIT = 4_000_000
SEED = 8273601
DRAWS = 10_000


def require(condition):
    if not condition:
        raise ValueError("invalid data")


def read(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    require(0 < len(data) <= LIMIT)
    return data


def unique(items):
    result = dict(items)
    require(len(items) == len(result))
    return result


def invalid_constant(value):
    raise ValueError("invalid number")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid_constant, parse_float=Decimal)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_panel(pin):
    raw = read(ROOT / "development.manifest.json")
    require(digest(raw) == pin)
    manifest = decode(raw)
    require(type(manifest) is dict and set(manifest) == FILES)
    files = {}
    for name in sorted(FILES):
        raw = read(ROOT / name)
        require(digest(raw) == manifest[name])
        if name.endswith(".json"):
            files[name] = decode(raw)
    cases, notes = files["development.json"], files["development.annotations.json"]
    require(len(cases) == len(notes) == 510 and {row["id"] for row in cases} == set(notes))
    for row in cases:
        require(row["operation"] == notes[row["id"]]["mode"] and row["truth"] in VERDICTS)
        require(row["subject"] in row["objective"])
    return cases, notes


def project(cases):
    return [{field: row[field] for field in VISIBLE if field in row} for row in cases]


def attach(cases, notes, predictions):
    require(type(predictions) is list and len(predictions) == len(cases))
    by_id = {}
    with_confidence = set()
    for p in predictions:
        require(type(p) is dict and set(p) in ({"id", "prediction"}, {"id", "prediction", "confidence"}))
        key = p["id"]
        require(type(key) is str and key in notes and key not in by_id)
        require(p["prediction"] in VERDICTS)
        with_confidence.add("confidence" in p)
        if "confidence" in p:
            value = p["confidence"]
            require(type(value) in (int, float, Decimal) and 0 <= value <= 1 and math.isfinite(value))
        by_id[key] = p
    require(len(with_confidence) == 1 and set(by_id) == set(notes))
    return [{**row, **notes[row["id"]], **by_id[row["id"]]} for row in cases]


def groups(rows, field):
    split = defaultdict(list)
    for row in rows:
        split[row[field]].append(row)
    return dict(sorted(split.items()))


def proportion(hits, n):
    if not n:
        return {"successes": hits, "n": n, "rate": None, "wilson_95": None}
    z = 1.959963984540054
    p = hits / n
    center = p + z * z / (2 * n)
    distance = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    norm = 1 + z * z / n
    lo = (center - distance) / norm if hits else 0
    hi = (center + distance) / norm if hits != n else 1
    return {"successes": hits, "n": n, "rate": p, "wilson_95": [lo, hi]}


def matrix(rows):
    table = {t: {p: 0 for p in VERDICTS} for t in VERDICTS}
    for row in rows:
        table[row["truth"]][row["prediction"]] += 1
    return table


def counts(table, y):
    tp = table[y][y]
    predicted = sum(row[y] for row in table.values())
    support = sum(table[y].values())
    return tp, predicted, support


def class_f1(table, y):
    tp, predicted, support = counts(table, y)
    return Fraction(2 * tp, predicted + support) if predicted + support else None


def balanced(table):
    positive, negative = (class_f1(table, y) for y in CERTAIN)
    return (positive + negative) / 2 if positive is not None and negative is not None else None


def number(value):
    return None if value is None else float(value)


def overview(rows):
    table = matrix(rows)
    correct = sum(table[y][y] for y in VERDICTS)
    covered = sum(table[y][p] for y in CERTAIN for p in CERTAIN)
    useful = sum(table[y][y] for y in CERTAIN)
    decidable = sum(sum(table[y].values()) for y in CERTAIN)
    classes = {}
    for label in VERDICTS:
        tp, predicted, support = counts(table, label)
        classes[label] = {
            "precision": proportion(tp, predicted), "recall": proportion(tp, support),
            "f1": number(class_f1(table, label)), "tp": tp, "fp": predicted - tp, "fn": support - tp,
        }
    return {
        "assessments": len(rows),
        "distinct_records": len({(r["catalog"], r["name"]) for r in rows}),
        "tasks": len({r["task"] for r in rows}), "correct": proportion(correct, len(rows)),
        "covered": proportion(covered, decidable), "useful": proportion(useful, decidable),
        "balanced_f1": number(balanced(table)), "classes": classes, "truth_by_prediction": table,
    }


def subset_rate(rows, success):
    return proportion(sum(bool(success(r)) for r in rows), len(rows))


def accuracy(rows):
    return subset_rate(rows, lambda r: r["prediction"] == r["truth"])


def contrasts(rows):
    pairs = defaultdict(list)
    for row in rows:
        pairs[row["catalog"], row["name"]].append(row)
    changed = [p for p in pairs.values() if set(CERTAIN) <= {r["truth"] for r in p}]
    return subset_rate(changed, lambda p: all(r["truth"] == r["prediction"] for r in p))


def resample(scores):
    # Resample entire catalogs. Retain the objectives within every sampled copy.
    blocks = [tuple(map(float, scores[key])) for key in sorted(scores)]
    rng = random.Random(SEED)
    values = []
    for _ in range(DRAWS):
        draw = [v for _ in blocks for v in rng.choice(blocks)]
        values.append(math.fsum(draw) / len(draw))
    values.sort()
    return {"unit": "catalog", "draws": DRAWS, "seed": SEED, "n": len(blocks),
            "percentile_95": [values[DRAWS // 40], values[DRAWS - DRAWS // 40 - 1]]}


def calibration(rows):
    if not rows or "confidence" not in rows[0]:
        return None
    bins = defaultdict(list)
    total = 0
    for r in rows:
        c = float(r["confidence"])
        y = int(r["prediction"] == r["truth"])
        total += (c - y) ** 2
        bins[min(9, int(c * 10))].append((c, y))
    ece = 0
    details = []
    for k, items in sorted(bins.items()):
        confidence = math.fsum(c for c, _ in items) / len(items)
        acc = proportion(sum(y for _, y in items), len(items))
        ece += len(items) * abs(acc["rate"] - confidence)
        details.append({"bin": k, "average_confidence": confidence, "accuracy": acc})
    return {"brier_correctness": total / len(rows), "ece_10": ece / len(rows), "bins": details}


def decision(actual, minimum_percent):
    if isinstance(actual, dict):
        actual = Fraction(actual["successes"], actual["n"]) if actual["n"] else None
    threshold = Fraction(minimum_percent, 100)
    return {"actual": number(actual), "minimum": float(threshold),
            "passed": None if actual is None else actual >= threshold}


def grade(rows):
    semantic = [r for r in rows if r["mode"] == "semantic"]
    literal = [r for r in rows if r["mode"] != "semantic"]
    tasks = {}
    scores, positives = [], []
    catalogs = defaultdict(list)
    for task, examples in groups(semantic, "task").items():
        table = matrix(examples)
        require(all(sum(table[y].values()) for y in CERTAIN))
        value = balanced(table)
        require(value is not None)
        scores.append(value)
        positives.append(class_f1(table, "match"))
        catalog = examples[0]["catalog"]
        catalogs[catalog].append(value)
        tasks[task] = {"catalog": catalog, "domain": examples[0]["domain"], **overview(examples)}
    require(scores)
    macro = sum(scores) / len(scores)
    stats, exact = overview(semantic), overview(literal)
    paraphrase = accuracy([r for r in semantic if r["stratum"] == "paraphrase"])
    controls = [r for r in semantic if r["stratum"] == "generic_control"]
    avoided = subset_rate(controls, lambda r: r["prediction"] != "match")
    corrected = accuracy([r for r in semantic if r["stratum"] in ("corrected_positive", "corrected_negative")])
    changed = contrasts(semantic)
    diagnostics = {
        "weakest_task": decision(min(scores), 60),
        "match_precision": decision(stats["classes"]["match"]["precision"], 95),
        "coverage": decision(stats["covered"], 90),
        "utility": decision(stats["useful"], 90),
        "paraphrase_recall": decision(paraphrase, 80),
        "appropriate_abstention": decision(stats["classes"]["unknown"]["recall"], 75),
        "generic_negatives_not_matched": decision(avoided, 100),
        "exact_operation_accuracy": decision(exact["correct"], 100),
    }
    length_groups = {
        "140_199": [r for r in semantic if len(r["description"]) < 200],
        "200_299": [r for r in semantic if 200 <= len(r["description"]) < 300],
        "300_430": [r for r in semantic if len(r["description"]) >= 300],
    }
    return {
        "summary": {
            "primary_semantic_macro_f1": decision(macro, 90),
            "positive_class_macro_f1": float(sum(positives) / len(positives)),
            "catalog_resampling": resample(catalogs), "reviewer_diagnostics": diagnostics,
            "semantic": stats, "literal": exact, "paraphrase_recall": paraphrase,
            "negative_controls_not_matched": avoided, "corrected_accuracy": corrected,
            "contrasts_semantic": changed, "contrasts_all_modes": contrasts(rows),
            "confidence": calibration(semantic),
        },
        "by_task": tasks,
        "by_domain": {k: overview(g) for k, g in groups(semantic, "domain").items()},
        "by_mode": {k: overview(g) for k, g in groups(rows, "mode").items()},
        "by_stratum": {k: overview(g) for k, g in groups(rows, "stratum").items()},
        "by_length": {k: overview(g) for k, g in length_groups.items()},
        "by_metadata": {k: overview([r for r in semantic if ("label" in r) == present])
                        for k, present in (("present", True), ("absent", False))},
        "errors": [{k: r[k] for k in ("id", "truth", "prediction", "stratum")}
                   for r in rows if r["truth"] != r["prediction"]],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("project", "score"))
    parser.add_argument("panel", choices=("development",))
    parser.add_argument("manifest_sha256")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--candidate")
    parser.add_argument("--config-sha256")
    args = parser.parse_args(argv)
    cases, notes = load_panel(args.manifest_sha256)
    blind = encode(project(cases))
    if args.mode == "project":
        require(args.predictions is args.candidate is args.config_sha256 is None)
        raw = blind
    else:
        require(args.predictions and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", args.candidate or ""))
        require(not args.config_sha256 or re.fullmatch(r"[0-9a-f]{64}", args.config_sha256))
        predictions = read(args.predictions)
        result = {
            "panel": args.panel, "manifest_sha256": args.manifest_sha256, "revision": args.candidate,
            "configuration_sha256": args.config_sha256, "predictions_sha256": digest(predictions),
            "projection_sha256": digest(blind),
            **grade(attach(cases, notes, decode(predictions))),
        }
        raw = encode(result)
    with args.out.open("xb") as stream:
        stream.write(raw)


def run(argv=None):
    try:
        main(argv)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, InvalidOperation):
        sys.exit("Panel or input failed validation. No result was accepted.")


if __name__ == "__main__":
    run()
