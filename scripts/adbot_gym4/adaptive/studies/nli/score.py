"""Score frozen development proposals. Run separately from predict.py after both panels finish."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median

LABELS = ("nonmatch", "match", "unknown")
ARMS = (
    "request",
    "scoped",
    "direct_only",
    "linked",
    "first",
    "clauses",
    "observations",
)
GUARDS = ("linked", "clauses", "observations")
ALL = (*ARMS, *(f"{name}_guard" for name in GUARDS))
COMPARISONS = (
    ("request", "scoped"),
    ("scoped", "direct_only"),
    ("scoped", "linked"),
    ("direct_only", "linked"),
    ("first", "linked"),
    ("linked", "clauses"),
    ("clauses", "observations"),
    *((a, f"{a}_guard") for a in GUARDS),
)
REPS = 2000
SEED = 2606
KEYS = {
    "phase2": "93ba0982e41b50d4e6e942b3aa2df71487807e11b21031a266b6660b054a6f02",
    "language": "ce854e0c28e68974f552739fbd846a458ed205e33ffe99aacd85f1ae73cf2db9",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rate(n, d):
    return round(n / d, 6) if d else None


def fraction(n, d):
    return {"n": n, "d": d, "rate": rate(n, d)}


def read(path, expected):
    if path.is_symlink() or digest(path) != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Repeated public ID")
    return {row["id"]: row for row in rows}


def matrix(rows):
    result = [0] * 9
    for row in rows:
        result[3 * LABELS.index(row["gold"]) + LABELS.index(row["decision"])] += 1
    return result


def classes(cm):
    out = {}
    for i, label in enumerate(LABELS):
        correct = cm[4 * i]
        actual, predicted = sum(cm[3 * i : 3 * i + 3]), sum(cm[i::3])
        out[label] = {
            "precision": fraction(correct, predicted),
            "recall": fraction(correct, actual),
            "f1": rate(2 * correct, predicted + actual) or 0.0,
        }
    return out


def accuracy(cm):
    return sum(cm[::4]) / sum(cm)


def macro(cm):
    return (
        sum(
            2 * cm[4 * i] / max(sum(cm[3 * i : 3 * i + 3]) + sum(cm[i::3]), 1)
            for i in range(3)
        )
        / 3
    )


def interval(samples):
    ordered = sorted(samples)
    return [round(ordered[ceil(p * REPS) - 1], 6) for p in (0.025, 0.975)]


def grouped(rows):
    groups = defaultdict(list)
    for item in rows:
        groups[item["group"]].append(item)
    return dict(sorted(groups.items()))


def bootstrap(rows):
    group_matrices = [matrix(items) for items in grouped(rows).values()]
    if len(group_matrices) < 2:
        return None
    rng = Random(SEED)
    scores = {"accuracy": [], "macro_f1": []}
    for _ in range(REPS):
        draws = rng.choices(group_matrices, k=len(group_matrices))
        cm = [sum(c) for c in zip(*draws, strict=True)]
        scores["accuracy"].append(accuracy(cm))
        scores["macro_f1"].append(macro(cm))
    return scores


def compare(rows, base, comp, draws):
    a, b = rows[base], rows[comp]
    corrected, damaged, evidence_fixed, evidence_harmed, changed = [], [], [], [], []
    for old, new in zip(a, b, strict=True):
        if (old["group"], old["id"], old["gold"]) != (
            new["group"],
            new["id"],
            new["gold"],
        ):
            raise ValueError("Unpaired result")
        if old["decision"] != new["decision"]:
            changed.append(old["id"])
        if old["right"] != new["right"]:
            (corrected if new["right"] else damaged).append(old["id"])
        if old["strict"] != new["strict"]:
            (evidence_fixed if new["strict"] else evidence_harmed).append(old["id"])
    return {
        "cases": len(a),
        "changed": len(changed),
        "corrected": corrected,
        "regressed": damaged,
        "corrected_exact": evidence_fixed,
        "regressed_exact": evidence_harmed,
        "accuracy_delta": round(accuracy(matrix(b)) - accuracy(matrix(a)), 6),
        "macro_f1_delta": round(macro(matrix(b)) - macro(matrix(a)), 6),
        "paired_ci95": {
            k: interval(
                [y - x for x, y in zip(draws[base][k], draws[comp][k], strict=True)]
            )
            for k in draws[base]
        }
        if draws[base]
        else None,
    }


def quality(rows):
    cm = matrix(rows)
    accepted = [r for r in rows if r["decision"] == "match"]
    determinate = [r for r in rows if r["gold"] != "unknown"]
    covered = [r for r in rows if r["decision"] != "unknown"]
    ref_hits = sum(len(r["refs"] & r["required"]) for r in covered)
    n_refs = sum(len(r["refs"]) for r in covered)
    return {
        "correct": fraction(sum(cm[::4]), len(rows)),
        "confusion_gold_by_prediction": [
            cm[start : start + 3] for start in range(0, 9, 3)
        ],
        "class": classes(cm),
        "macro_f1": round(macro(cm), 6),
        "unsupported_label": fraction(
            sum(not r["right"] for r in accepted), len(accepted)
        ),
        "unsupported_missing_ref_or_label": fraction(
            sum(not r["sufficient"] for r in accepted), len(accepted)
        ),
        "unsupported_inexact_ref_or_label": fraction(
            sum(not r["strict"] for r in accepted), len(accepted)
        ),
        "exact_refs_and_label": fraction(sum(r["strict"] for r in rows), len(rows)),
        "reference_precision_if_decisive": fraction(ref_hits, n_refs),
        "reference_recall_on_determinate": fraction(
            sum(
                len(r["refs"] & r["required"])
                for r in determinate
                if r["decision"] != "unknown"
            ),
            sum(len(r["required"]) for r in determinate),
        ),
        "exact_refs_and_label_on_determinate": fraction(
            sum(r["strict"] for r in determinate), len(determinate)
        ),
        "wrong_abstention": fraction(cm[2] + cm[5], len(determinate)),
        "appropriate_abstention": fraction(cm[8], sum(cm[6:])),
        "coverage": fraction(len(covered), len(rows)),
        "selective_accuracy": fraction(sum(r["right"] for r in covered), len(covered)),
    }


def stages(rows):
    counts = Counter()
    counters = Counter()
    for row in rows:
        before = row["proposal"] == row["gold"]
        after = row["right"]
        if row["scope_error"]:
            stage = "compile_failure"
        elif row["required"] - row["retrieved"]:
            stage = "reference_omitted"
        elif not row["retrieved"]:
            stage = "empty_context"
        elif not before:
            stage = "proposal_wrong_despite_retrieved_refs"
        elif not after:
            stage = "clarification_overrode_correct"
        elif not row["strict"]:
            stage = "correct_inexact_refs"
        else:
            stage = "correct_exact_refs"
        counts[stage] += 1
        counters["changed_by_scope"] += int(row["proposal"] != row["decision"])
        counters["corrected_by_scope"] += int(after and not before)
        counters["damaged_by_scope"] += int(before and not after)
        counters["conflict"] += int(row["conflict"])
        counters["missing_reference"] += int(bool(row["required"] - row["retrieved"]))
        counters["final_errors_with_full_references"] += int(
            (not after)
            and bool(row["retrieved"])
            and not row["scope_error"]
            and row["required"] <= row["retrieved"]
        )
    return {"first_obstacle_or_result": dict(counts), "indicators": dict(counters)}


def confidence(rows):
    # Whole-hypothesis raw predictions only. No probability is inferred for a conjunction.
    cases = [r for r in rows if r["prob"] is not None]
    if not cases:
        return None
    bins = [[] for _ in range(10)]
    brier = 0.0
    for r in cases:
        bins[min(9, int(10 * max(r["prob"])))].append(r)
        brier += sum(
            (prob - int(label == r["gold"])) ** 2
            for prob, label in zip(r["prob"], LABELS, strict=True)
        )
    ece = sum(
        abs(
            sum(max(r["prob"]) for r in group)
            - sum(r["proposal"] == r["gold"] for r in group)
        )
        for group in bins
    ) / len(cases)
    curve = []
    for floor in (0.0, 0.5, 0.7, 0.8, 0.9, 0.95):
        kept = [
            r for r in cases if max(r["prob"]) >= floor and r["proposal"] != "unknown"
        ]
        curve.append(
            {
                "threshold": floor,
                "coverage": fraction(len(kept), len(cases)),
                "risk": fraction(
                    sum(r["proposal"] != r["gold"] for r in kept), len(kept)
                ),
            }
        )
    return {
        "rows": len(cases),
        "brier": round(brier / len(cases), 6),
        "ece": round(ece, 6),
        "curve": curve,
    }


def resources(rows, first_trial):
    trials = [r["usage"] for r in rows]
    warm = [1000 * u["wall_s"] for u in trials[1 if first_trial else 0 :] if u["calls"]]

    def quantiles(latency):
        return {
            "count": len(latency),
            "median_ms": round(median(latency), 3),
            "p95_ms": round(sorted(latency)[ceil(0.95 * len(latency)) - 1], 3),
        }

    return {
        **{k: round(sum(u[k] for u in trials), 5) for k in trials[0]},
        "max_calls": max(u["calls"] for u in trials),
        "max_padded_tokens": max(u["padded_tokens"] for u in trials),
        "warm_inference_rows": quantiles(warm) if warm else None,
        "all_rows": quantiles([u["wall_s"] * 1000 for u in trials]),
    }


def record(obs, inp, key, arm):
    gold, required, group = key["label"], set(key["evidence"]), key["domain"]
    if gold not in LABELS or len(required) != len(key["evidence"]):
        raise ValueError("Invalid reference")

    base = arm.removesuffix("_guard")
    raw = obs["arms"][base]
    decision = raw["guarded"] if base != arm else raw
    right = decision["decision"] == gold
    refs, read_ids = set(decision["refs"]), set(raw["read"])
    source_ids = {p["id"] for p in inp["passages"]}
    if not (refs <= read_ids <= source_ids and required <= source_ids):
        raise ValueError("Evidence outside the input or read set")
    if raw["usage"]["calls"] > 4 or raw["usage"]["padded_tokens"] > 16384:
        raise ValueError("Budget exceeded")
    return {
        "id": obs["id"],
        "gold": gold,
        "decision": decision["decision"],
        "proposal": decision["proposal"],
        "eligible_graph": obs["scope"] is not None and not obs["clarification"],
        "has_external_subject": any(t != "direct" for t in obs["attribution"].values()),
        "multi_passage": len(inp["passages"]) > 1,
        "scope_error": base != "request" and obs["scope"] is None,
        "scope_blocked": base != "request" and bool(obs["clarification"]),
        "conflict": bool(decision.get("conflicts")),
        "refs": refs,
        "retrieved": read_ids,
        "required": required,
        "right": right,
        "strict": right and refs == required,
        "sufficient": right and required <= refs,
        "group": group,
        "contradiction": key["contradiction"],
        "flags": key["flags"],
        "paraphrase": key["paraphrase"],
        "counterfactual": key["counterfactual"],
        "usage": raw["usage"],
        "prob": raw["scores"][0]["prob"]
        if raw["scores"] and base == arm and base not in ("clauses", "observations")
        else None,
    }


def details(rows):
    cm = matrix(rows)
    return {
        "correct": sum(cm[::4]),
        "n": sum(cm),
        "macro_f1_3way": round(macro(cm), 6),
        "confusion": cm,
        "accepted": sum(cm[1::3]),
        "accepted_correct": cm[4],
        "exact_correct": sum(r["strict"] for r in rows),
    }


def paired_diagnostics(rows, kind):
    groups = defaultdict(list)
    for row in rows:
        if row[kind]:
            groups[row[kind]].append(row)
    if any(len(items) != 2 for items in groups.values()):
        raise ValueError("Unpaired public groups")
    return {
        "groups": len(groups),
        "same_prediction": sum(
            a["decision"] == b["decision"] for a, b in groups.values()
        ),
        "both_labels_correct": sum(
            a["right"] and b["right"] for a, b in groups.values()
        ),
        "both_labels_and_refs_exact": sum(
            a["strict"] and b["strict"] for a, b in groups.values()
        ),
    }


def contradiction(rows):
    # A local conflict and a conclusive nonmatch both indicate counterevidence.
    flags = [
        (r["contradiction"], r["decision"] == "nonmatch" or r["conflict"]) for r in rows
    ]
    n = sum(a and b for a, b in flags)
    pos = sum(a for a, _ in flags)
    proposed = sum(b for _, b in flags)
    return {
        "precision": fraction(n, proposed),
        "recall": fraction(n, pos),
        "f1": rate(2 * n, proposed + pos),
    }


def panel_score(rows, panel):
    measures = {}
    draws = {arm: bootstrap(rows[arm]) for arm in ALL}
    for arm in ALL:
        subset = rows[arm]
        group_summary = {k: details(group) for k, group in grouped(subset).items()}
        worst = min(g["correct"] / g["n"] for g in group_summary.values())
        measures[arm] = {
            **quality(subset),
            "stages": stages(subset),
            "pre_scope_probability": confidence(subset),
            "scoped_subset": details([r for r in subset if r["eligible_graph"]]),
            "external_subject_subset": details(
                [r for r in subset if r["has_external_subject"]]
            ),
            "multi_passage_subset": details([r for r in subset if r["multi_passage"]]),
            "domain_groups": group_summary,
            "contradiction": contradiction(subset),
            "paraphrase": paired_diagnostics(subset, "paraphrase"),
            "counterfactual": paired_diagnostics(subset, "counterfactual"),
            "flags": {
                key: details([r for r in subset if key in r["flags"]])
                for key in sorted({flag for row in subset for flag in row["flags"]})
            },
            "worst_domain_accuracy": round(worst, 6),
            "ci95": {k: interval(v) for k, v in draws[arm].items()}
            if draws[arm]
            else None,
        }
        if arm in ARMS:
            measures[arm]["resource_use"] = resources(
                subset, panel == "phase2" and arm == "request"
            )
    return {
        "arms": measures,
        "comparisons": {
            f"{a}_to_{b}": compare(rows, a, b, draws) for a, b in COMPARISONS
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    public = args.root / "scripts/adbot_gym4/adaptive/public"
    meta = json.loads((args.run / "frozen.json").read_text())
    if meta["label_order"] != list(LABELS):
        raise ValueError("Class ordering")
    script = Path(__file__)
    if (
        digest(script.with_name("predict.py")) != meta["prediction_script_sha256"]
        or digest(script.with_name("protocol.md")) != meta["protocol_sha256"]
    ):
        raise ValueError("Source changed since prediction")
    all_panels = {}
    for panel in ("phase2", "language"):
        inputs = read(public / panel / "inputs.jsonl", meta["inputs_sha256"][panel])
        observations = read(
            args.run / f"{panel}.jsonl", meta["prediction_sha256"][panel]
        )
        if set(inputs) != set(observations):
            raise ValueError("Prediction coverage")
        for uid, task in inputs.items():
            content = (
                json.dumps(task, sort_keys=True, separators=(",", ":"), allow_nan=False)
                + "\n"
            )
            if (
                sha256(content.encode()).hexdigest()
                != observations[uid]["input_sha256"]
            ):
                raise ValueError("Changed input")
        all_panels[panel] = (inputs, observations)
    results = {
        "bootstrap": {"replicates": REPS, "seed": SEED, "quantiles": [0.025, 0.975]},
        "label_order": LABELS,
        "prediction_meta_sha256": digest(args.run / "frozen.json"),
        "scorer_sha256": digest(script),
    }
    for panel, (inputs, observations) in all_panels.items():
        keyfile = public / panel / "keys.jsonl"
        key_digest = KEYS[panel]
        keys = read(keyfile, key_digest)
        if set(keys) != set(inputs):
            raise ValueError("Reference coverage")
        rows = {a: [] for a in ALL}
        for uid, task in inputs.items():
            for arm in ALL:
                rows[arm].append(record(observations[uid], task, keys[uid], arm))
        results[panel] = {
            "keys_sha256": key_digest,
            "cases": len(inputs),
            "objectives": len({x["objective"] for x in inputs.values()}),
            "entities": len({x["entity"] for x in inputs.values()}),
            "groups": len(grouped(rows["request"])),
            "scope_failures": sum(row["scope_error"] for row in rows["linked"]),
            "scope_clarifications": sum(row["scope_blocked"] for row in rows["linked"]),
            "compiler_s": round(sum(o["compiler_s"] for o in observations.values()), 6),
            **panel_score(rows, panel),
        }
    with args.out.open("x") as f:
        json.dump(results, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
