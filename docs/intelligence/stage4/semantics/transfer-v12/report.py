"""Score complete receipts. The grader never imports the classifier."""
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

from project import HERE, observed, source
from long import load


CLASSES = ("match", "nonmatch", "unknown")
RAW = HERE / "raw"


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def group(data, key):
    result = defaultdict(list)
    for row in data:
        result[key(row)].append(row)
    return result


def rates(pairs, label):
    tp = pairs.count((label, label))
    offered = sum(p == label for _, p in pairs)
    actual = sum(y == label for y, _ in pairs)
    return {"precision": tp / offered if offered else 0., "recall": tp / actual if actual else 0.,
            "f1": 2 * tp / (offered + actual) if offered + actual else 0.}


def score(rows):
    paired = [(r["truth"], r["prediction"]) for r in rows]
    confusion = {y: {p: paired.count((y, p)) for p in CLASSES} for y in CLASSES}
    scores = {}
    for task, examples in group(rows, lambda r: r["objective"]).items():
        pairs = [(r["truth"], r["prediction"]) for r in examples]
        scores[task] = {key: rates(pairs, key) for key in CLASSES}
    averages = {c: {k: mean(v[c][k] for v in scores.values()) for k in ("precision", "recall", "f1")}
                for c in CLASSES}
    for c in CLASSES[:2]:
        averages[c]["gap_from_target"] = averages[c]["f1"] - .9
    f1 = {k: mean(v[label]["f1"] for label in CLASSES) for k, v in scores.items()}
    paraphrases = [r for r in rows if r["kind"] == "paraphrase" and r["truth"] == "match"]
    abstain = sum(p == "unknown" for y, p in paired)
    resolved = [(y, p) for y, p in paired if y != "unknown"]
    missed = sum(p == "unknown" for _, p in resolved)
    return {
        "rows": len(rows), "correct": sum(p == y for y, p in paired), "confusion": confusion,
        "balanced_f1": mean(averages[c]["f1"] for c in CLASSES[:2]),
        "three_class_f1": mean(f1.values()), "worst_three_class_f1": min(f1.values()),
        "false_matches": sum(p == "match" != y for y, p in paired),
        "false_nonmatches": sum(p == "nonmatch" != y for y, p in paired),
        "match": rates(paired, "match"), "unknown": rates(paired, "unknown"),
        "paraphrases": [sum(r["prediction"] == "match" for r in paraphrases), len(paraphrases)],
        "abstentions": [abstain, abstain / len(rows)], "missed_known": [missed, missed / len(resolved)],
        "known_correct": sum(p == y for y, p in resolved) / len(resolved),
        "class_means": averages, "objective_scores": scores,
    }


def diagnostic(panel, side):
    data = source(panel)
    receipts = read(RAW / f"{panel}-{side}.jsonl")
    keys = [r["id"] for r in data]
    if len(set(keys)) != len(keys) or keys != [p[0] for p in receipts]:
        raise ValueError("Missing, duplicate or reordered row")
    bad = 0
    for row, (_, pred, method, quote, us, calls, tokens, hits) in zip(data, receipts, strict=True):
        if pred not in CLASSES or method == "unavailable" or calls + hits > 8:
            raise ValueError("Run error")
        view = observed(row)
        if pred != "unknown" and (not quote or not any(quote in view[k] for k in ("name", "label", "description"))):
            bad += 1
        if row["truth"] == "excluded":
            row["truth"] = "nonmatch"
        row["prediction"] = pred
    result = score(data)
    timings = sorted(p[4] for p in receipts)
    result["resources"] = {
        "missing_or_nonlocal_quotes": bad,
        "latency_median_ms": median(timings) / 1000, "p95_ms": timings[math.ceil(.95 * len(timings)) - 1] / 1000,
        "pairs": sum(p[5] for p in receipts), "tokens": sum(p[6] for p in receipts),
        "hits": sum(p[7] for p in receipts),
    }
    if panel != "holdout":
        cards = list(group(data, lambda r: (r["domain"], r["name"])).values())
        if any(len(card) != 2 or len({r["description"] for r in card}) != 1 for card in cards):
            raise ValueError("Comparison across unrelated observations")
        changed = [card for card in cards if card[0]["truth"] != card[1]["truth"]]
        for key, subset in [("both", cards), ("both_changed", changed)]:
            n = sum(all(r["truth"] == r["prediction"] for r in card) for card in subset)
            result[key] = [n, len(subset), n / len(subset)]
    return result


def long_catalog(root, side):
    data, notes = load(root, "development.json"), load(root, "development.annotations.json")
    batches = read(RAW / f"long-{side}.jsonl")
    results = [p for batch in batches for p in batch["results"]]
    if any(b["usage"]["unavailable"] for b in batches):
        raise ValueError("Missing measurement")
    literal = []
    for (identifier, prediction, method), row in zip(results, data, strict=True):
        if identifier != row["id"] or prediction not in CLASSES:
            raise ValueError("Unexpected result")
        if row["operation"] != "semantic":
            literal.append(prediction == row["truth"])
        else:
            row.update(prediction=prediction, kind=notes[identifier]["stratum"], objective=notes[identifier]["task"])
    result = score([r for r in data if r["operation"] == "semantic"])
    result["literal"] = [sum(literal), len(literal)]
    result["resources"] = {k: sum(b["usage"][k] for b in batches) for k in ("pairs", "tokens", "cpu_ms", "cache_hits")}
    result["resources"]["elapsed_seconds"] = batches[-1]["end_s"]
    return result


def editorial(evidence):
    from replay import cases
    import sys
    sys.path.insert(0, str(evidence / "layout-transfer"))
    import observe
    old = read(evidence / "reproduced/r11-native/signals.jsonl")
    layout = read(evidence / "layout-transfer/observations.jsonl")
    gold = {row["id"]: y["truth"] for panel in observe.transfer.ALL
            for row, y in observe.transfer.cases(panel, observe.transfer.NEWDEV) if row["operation"] == "semantic"}
    prior = {r["id"]: r["prediction"] for r in old if r["id"] in gold}
    prior_ext = {r["signal"]["id"]: r["signal"]["prediction"] for r in layout}
    outputs = [r for shard in range(3) for r in read(RAW / f"editorial-{shard}.jsonl")]
    native = {r[0]: r[1][0] for r in outputs}
    perturbed = {r[0]: r[2][0] for r in outputs}
    if (len(outputs) != len(gold) or len(gold) != 1393 or any(
            set(p) != set(gold) or set(p.values()) - set(CLASSES) for p in (prior, prior_ext, native, perturbed))
            or len(list(cases(evidence))) != len(outputs)):
        raise ValueError("Invalid replay")

    def counts(a, b):
        return {"correct": sum(b[k] == y for k, y in gold.items()),
                "false_matches": sum(b[k] == "match" != y for k, y in gold.items()),
                "changes": sum(a[k] != b[k] for k in gold),
                "losses": sum(a[k] == y != b[k] for k, y in gold.items()),
                "gains": sum(b[k] == y != a[k] for k, y in gold.items())}

    return {"baseline": counts(prior, prior), "baseline_extended": counts(prior, prior_ext),
            "final": counts(prior, native), "final_extended": counts(prior_ext, perturbed),
            "final_sensitivity": counts(native, perturbed)}


if __name__ == "__main__":
    if len(sys.argv) > 2:
        RAW = Path(sys.argv[2]).resolve()
    results = {}
    for panel in ("holdout", "challenge", "replica"):
        revisions = ["baseline", "validation", "final"] if panel == "replica" else ["baseline", "first", "review", "validation", "final"]
        results[panel] = {side: diagnostic(panel, side) for side in revisions}
    if len(sys.argv) >= 2:
        evidence = Path(sys.argv[1]).resolve()
        results["long"] = {s: long_catalog(evidence / "released-longcatalog", s) for s in ("baseline", "final")}
        results["editorial"] = editorial(evidence)
    print(json.dumps(results, indent=2, sort_keys=True))
