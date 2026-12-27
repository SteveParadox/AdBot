"""Strict external score computation for committed public NLI interventions."""

from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from random import Random
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import attributed, LABELS, METHODS, SPLITS, panel_path, digest  # noqa: E402
from seal import check  # noqa: E402

SEED = 700419
DRAWS = 2000
PRED = (*LABELS, "error")
TRANSITIONS = (
    ("unfiltered", "full"),
    ("first", "full"),
    ("full", "scope"),
    ("scope", "atoms"),
    ("atoms", "sources"),
    ("scope", "agreement"),
)


def ratio(n, d):
    if not 0 <= n <= d:
        raise ValueError("Invalid counts")
    if not d:
        return {"n": n, "d": d, "rate": None, "wilson95": None}
    z = 1.959964
    p = n / d
    den = 1 + z * z / d
    center = (p + z * z / (2 * d)) / den
    delta = z * math.sqrt(p * (1 - p) / d + z * z / (4 * d * d)) / den
    return {
        "n": n,
        "d": d,
        "rate": round(p, 6),
        "wilson95": [
            round(max(0.0, center - delta), 6),
            round(min(1.0, center + delta), 6),
        ],
    }


def divide(n, d):
    return round(n / d, 6) if d else None


def percentiles(values):
    if not values:
        return None
    data = sorted(values)
    return {
        "median": median(data),
        "p95": data[math.ceil(0.95 * len(data)) - 1],
        "max": data[-1],
    }


def interval(values):
    data = sorted(x for x in values if x is not None)
    if not data:
        return {"defined": 0, "ci95": None}
    return {
        "defined": len(data),
        "ci95": [data[int(0.025 * len(data))], data[math.ceil(0.975 * len(data)) - 1]],
    }


def matrix(rows):
    table = Counter((r["gold"], r["label"]) for r in rows)
    return [table[a, b] for a in LABELS for b in PRED]


def matrix_metrics(values):
    by_class = {}
    for i, key in enumerate(LABELS):
        truth = sum(values[4 * i : 4 * i + 4])
        proposed = sum(values[i::4])
        tp = values[5 * i]
        by_class[key] = (
            tp,
            proposed,
            truth,
            divide(2 * tp, proposed + truth) if truth else None,
        )
    f1s = [v[3] for v in by_class.values()]
    return by_class, (None if None in f1s else divide(sum(f1s), len(LABELS)))


def grouped(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(row)
    return groups


def resample(items):
    rng = Random(SEED)
    for _ in range(DRAWS):
        yield list(
            map(sum, zip(*(rng.choice(items) for _ in range(len(items))), strict=True))
        )


def uncertainty(groups):
    items = []
    for rows in groups.values():
        items.append(matrix(rows) + [sum(r["supported"] for r in rows), len(rows)])
    score = []
    precise = []
    for result in resample(items):
        score.append(matrix_metrics(result[:12])[1])
        precise.append(divide(result[-2], result[-1]))
    return dict(
        seed=SEED,
        draws=DRAWS,
        groups=len(groups),
        macro_f1=interval(score),
        supported=interval(precise),
    )


def by_class(rows):
    vector = matrix(rows)
    cls, macro = matrix_metrics(vector)
    classes = {
        key: dict(precision=ratio(tp, output), recall=ratio(tp, actual), f1=f1)
        for key, (tp, output, actual, f1) in cls.items()
    }
    return dict(
        table=[vector[i : i + 4] for i in (0, 4, 8)], classes=classes, macro_f1=macro
    )


def paired(before, after):
    effects = defaultdict(list)
    gains = losses = added = removed = wrong = 0
    for a, b in zip(before, after, strict=True):
        if a["id"] != b["id"] or a["group"] != b["group"]:
            raise ValueError("Unpaired interventions")
        gains += b["ok"] and not a["ok"]
        losses += a["ok"] and not b["ok"]
        added += b["supported"] and not a["supported"]
        removed += a["supported"] and not b["supported"]
        wrong += not a["ok"] and not b["ok"]
        effects[a["group"]].append(
            (int(b["ok"]) - int(a["ok"]), int(b["supported"]) - int(a["supported"]))
        )
    numerator = [
        (sum(a for a, _ in changes), sum(b for _, b in changes), len(changes))
        for changes in effects.values()
    ]
    draws = list(resample(numerator))
    return dict(
        n=len(before),
        labels_improved=gains,
        labels_lost=losses,
        both_wrong=wrong,
        delta=divide(gains - losses, len(before)),
        paired_interval=interval([divide(a, d) for a, _, d in draws]),
        supported_gained=added,
        supported_lost=removed,
        supported_delta=divide(added - removed, len(before)),
        paired_supported_interval=interval([divide(b, d) for _, b, d in draws]),
        agreement=ratio(
            sum(
                a["label"] == b["label"] and a["label"] != "error"
                for a, b in zip(before, after, strict=True)
            ),
            len(before),
        ),
    )


def reliability(rows):
    block = [r for r in rows if r["prob"] is not None]
    if not block:
        return None
    brier = 0
    scores = []
    for row in block:
        probability = row["prob"]
        brier += sum(
            (p - float(label == row["gold"])) ** 2
            for p, label in zip(probability, LABELS, strict=True)
        )
        scores.append((max(probability), row["ok"], row["label"] != "unknown"))
    bins = []
    for j in range(10):
        sample = [item for item in scores if min(9, int(item[0] * 10)) == j]
        if sample:
            n = len(sample)
            bins.append(
                dict(
                    lower=j / 10,
                    n=n,
                    mean=divide(sum(p for p, _, _ in sample), n),
                    accuracy=divide(sum(ok for _, ok, _ in sample), n),
                )
            )
    selective = []
    for threshold in (0.0, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99):
        selected = [ok for p, ok, decisive in scores if decisive and p >= threshold]
        selective.append(
            dict(
                threshold=threshold,
                covered=len(selected),
                eligible=len(rows),
                risk=divide(len(selected) - sum(selected), len(selected)),
            )
        )
    return dict(
        n=len(scores),
        multiclass_brier=divide(brier, len(scores)),
        bins=bins,
        top_ece=divide(
            sum(r["n"] * abs(r["mean"] - r["accuracy"]) for r in bins), len(scores)
        ),
        risk_coverage=selective,
    )


def summarize(rows):
    def fraction(test, include=lambda r: True):
        sub = [r for r in rows if include(r)]
        return ratio(sum(bool(test(r)) for r in sub), len(sub))

    groups = grouped(rows)
    results = {}
    for group, subset in sorted(groups.items()):
        results[group] = {
            "n": len(subset),
            "correct": sum(r["ok"] for r in subset),
            "supported": sum(r["supported"] for r in subset),
            "macro_f1": matrix_metrics(matrix(subset))[1],
        }
    worst = min(prec["supported"] / prec["n"] for prec in results.values())
    reasons = {}
    for reason in sorted({r["reason"] for r in rows}):
        subset = [r for r in rows if r["reason"] == reason]
        reasons[reason] = dict(
            n=len(subset),
            correct=sum(r["ok"] for r in subset),
            supported=sum(r["supported"] for r in subset),
        )
    resource = {
        k: sum(r[k] for r in rows)
        for k in ("calls", "tokens", "padded", "pairs", "wall_us", "cpu_us")
    }
    resource["wall"] = percentiles([r["wall_us"] for r in rows])
    resource["cpu"] = percentiles([r["cpu_us"] for r in rows])
    contradiction = None
    if all(type(r["adverse"]) is bool for r in rows):
        tp = sum(r["adverse"] and r["contradiction"] for r in rows)
        expected = sum(r["adverse"] for r in rows)
        issued = sum(r["contradiction"] for r in rows)
        contradiction = dict(
            tp=tp,
            expected=expected,
            issued=issued,
            f1=divide(2 * tp, expected + issued),
        )
    return {
        "n": len(rows),
        **by_class(rows),
        "correct": fraction(lambda r: r["ok"]),
        "supported": fraction(lambda r: r["supported"]),
        "errors": fraction(lambda r: r["label"] == "error"),
        "issued": fraction(lambda r: r["label"] in ("match", "nonmatch")),
        "unsupported_acceptances": fraction(
            lambda r: not r["supported"], lambda r: r["label"] == "match"
        ),
        "wrong_abstention": fraction(
            lambda r: r["label"] == "unknown", lambda r: r["gold"] != "unknown"
        ),
        "appropriate_abstention": fraction(
            lambda r: r["label"] == "unknown", lambda r: r["gold"] == "unknown"
        ),
        "evidence_precision": ratio(
            sum(r["correct_refs"] for r in rows), sum(r["submitted"] for r in rows)
        ),
        "evidence_recall": ratio(
            sum(r["correct_refs"] for r in rows), sum(r["required"] for r in rows)
        ),
        "contradiction": contradiction,
        "reasons": reasons,
        "diagnosis": Counter(row["diagnosis"] for row in rows),
        "slices": {
            flag: fraction(
                lambda r: flag in r["flags"] and r["supported"],
                lambda r: flag in r["flags"],
            )
            for flag in sorted({s for r in rows for s in r["flags"]})
        },
        "reliability": reliability(rows),
        "cluster": uncertainty(groups),
        "worst_supported": round(worst, 6),
        "worst_groups": [
            name for name, r in results.items() if r["supported"] / r["n"] == worst
        ],
        "per_group": results,
        "resource": resource,
    }


def assess(item, key, guess):
    if key["id"] != item["id"] or key["label"] not in LABELS:
        raise ValueError("Misaligned key")
    passages = [row["id"] for row in item["passages"]]
    indices = guess["evidence"]
    if (
        not isinstance(indices, list)
        or len(indices) != len(set(indices))
        or any(type(k) is not int or k < 0 or k >= len(passages) for k in indices)
    ):
        raise ValueError("Unsupported citation indices")
    references = {passages[i] for i in indices}
    required = set(key["evidence"])
    if (
        len(required) != len(key["evidence"])
        or not required.issubset(passages)
        or len(set(passages)) != len(passages)
        or not required
        and key["label"] != "unknown"
    ):
        raise ValueError("Inconsistent evidence set")
    exact = guess["label"] == key["label"]
    supported = exact and required == references
    read = (
        {passages[k] for record in guess.get("outputs", []) for k in record["passages"]}
        if "outputs" in guess
        else references
    )
    if supported:
        diagnosis = "supported"
    elif guess["label"] == "error":
        diagnosis = "error"
    elif guess["reason"] in ("clarify", "attribution"):
        diagnosis = guess["reason"]
    elif not required.issubset(read):
        diagnosis = "outside_context"
    elif not exact:
        diagnosis = "inference"
    else:
        diagnosis = "citation"
    group = key.get("domain") or key.get("family")
    if not group:
        raise ValueError("Missing grouping information")
    prob = None
    if guess["reason"] == "pair":
        x = guess["outputs"][0]["logits"][0]
        z = [math.exp(logit - max(x)) for logit in x]
        if len(z) != 3 or LABELS[z.index(max(z))] != guess["label"]:
            raise ValueError("Score inconsistent with NLI label")
        prob = [p / sum(z) for p in z]
    return dict(
        id=item["id"],
        group=group,
        gold=key["label"],
        label=guess["label"],
        ok=exact,
        diagnosis=diagnosis,
        expanded=len(attributed(item)) > 1,
        identity_filter=len(attributed(item)) < len(passages),
        supported=supported,
        correct_refs=len(required & references) if exact else 0,
        required=len(required),
        submitted=len(references),
        contradiction=guess["contradiction"],
        adverse=key.get("contradiction"),
        flags=key.get("flags", []),
        prob=prob,
        reason=guess["reason"],
        **{
            k: guess[k]
            for k in ("calls", "pairs", "padded", "tokens", "wall_us", "cpu_us")
        },
    )


def distinct_order(path):
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    index = {r["id"]: r for r in rows}
    if not rows or len(rows) != len(index):
        raise ValueError("Repeated case identifier")
    return index


def score(root, folder):
    sealed = check(folder)
    stamp = digest(folder / "sealed.json")
    rows_by_variant = {}
    files = {}
    for split, (_, expected) in SPLITS.items():
        inputs = panel_path(root, split)
        answers = inputs.with_name("keys.jsonl")
        if digest(inputs) != expected:
            raise ValueError("Unregistered public data")
        files[split] = dict(inputs=expected, keys=digest(answers))
        cases = distinct_order(inputs)
        key = distinct_order(answers)
        if key.keys() != cases.keys():
            raise ValueError("Incompatible reference set")
        by_variant = {}
        for variant in sealed["runs"]:
            records = distinct_order(folder / variant / (split + ".jsonl"))
            if list(records) != list(cases):
                raise ValueError("Submission row order differs")
            by_variant[variant] = {
                m: [
                    assess(case, key[i], records[i]["results"][m])
                    for i, case in cases.items()
                ]
                for m in METHODS
            }
        rows_by_variant[split] = by_variant
    scores = {}
    model_effects = {}
    for split, variant_rows in rows_by_variant.items():
        scores[split] = {}
        model_effects[split] = {}
        for variant, methods in variant_rows.items():
            scores[split][variant] = {
                "summary": {name: summarize(rows) for name, rows in methods.items()},
                "changes": {
                    a + "_to_" + b: paired(methods[a], methods[b])
                    for a, b in TRANSITIONS
                },
            }
            for left, eligibility in (
                ("first", "expanded"),
                ("unfiltered", "identity_filter"),
            ):
                old = [r for r in methods[left] if r[eligibility]]
                new = [r for r in methods["full"] if r[eligibility]]
                if old:
                    scores[split][variant]["changes"][eligibility] = paired(old, new)
            if "fp32" in variant_rows and variant != "fp32":
                model_effects[split]["fp32_to_" + variant] = {
                    method: paired(variant_rows["fp32"][method], methods[method])
                    for method in METHODS
                }
    if check(folder) != sealed or digest(folder / "sealed.json") != stamp:
        raise ValueError("Seal changed during scoring")
    return dict(
        scorer=digest(HERE / "score.py"),
        seal=stamp,
        inputs=files,
        gold_order=LABELS,
        forecast_order=PRED,
        methods=scores,
        quantization=model_effects,
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scores = score(args.root.resolve(), args.folder.resolve())
    with args.out.open("x") as stream:
        stream.write(
            json.dumps(scores, allow_nan=False, sort_keys=True, separators=(",", ":"))
            + "\n"
        )
    print(digest(args.out))
