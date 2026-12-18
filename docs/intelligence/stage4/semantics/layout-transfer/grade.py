"""Paired layout diagnostics. Read complete files and reuse the original metric definitions."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from observe import transfer, transform
from report import LABELS, summarize
from audit import gate


def index(path, key):
    receipts = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        identifier = key(row)
        if identifier in receipts:
            raise ValueError("Duplicated observation")
        receipts[identifier] = row
    return receipts


def evidence(native, layout):
    scores = index(native / "signals.jsonl", lambda row: row["id"])
    costs = index(native / "timings.jsonl", lambda row: row["id"])
    meta = json.loads((native / "resources.json").read_text())
    assert meta["inputs"] == transfer.INPUTS and meta["ai_provider"] == "disabled"
    extended = index(layout, lambda row: row["signal"]["id"])
    rows = []
    for panel in transfer.ALL:
        for item, reference in transfer.cases(panel, transfer.NEWDEV):
            key = item["id"]
            score = scores.pop(key)
            cost = costs.pop(key)
            if item["operation"] != "semantic":
                continue
            obs = extended.pop(key)
            style, extra = transform(item)
            if (obs["style"] != style or obs["panel"] != panel or obs["usage"]["id"] != key
                    or obs["policy"] != meta["policy"] or obs["asset"] != meta["asset"]):
                raise ValueError(f"Receipt mismatch {key}")
            for sig, used in [(score, cost), (obs["signal"], obs["usage"])]:
                if (sig["prediction"] not in LABELS or sig["method"] == "unavailable" or used["unavailable"]
                        or used["pairs"] + used["cache_hits"] > 8):
                    raise ValueError(f"Unavailable or invalid assessment {key}")
            rows.append({
                **reference, "panel": panel, "id": key, "style": style, "record": (
                    item["name"], item["description"], item.get("label"), tuple(item.get("tags", [])),
                ), "original": score["prediction"], "extended": obs["signal"]["prediction"],
                "observed": {"original": item, "extended": extra},
                "signals": {"original": score, "extended": obs["signal"]},
                "costs": {"original": cost, "extended": obs["usage"]},
            })
    if scores or costs or extended:
        raise ValueError("Unexpected observations")
    return rows


def measures(rows, field, signal=None):
    scores = summarize(rows, field)
    scores["correct"] = sum(row[field] == row["truth"] for row in rows)
    scores["unsupported_matches"] = sum(row[field] == "match" != row["truth"] for row in rows)
    if signal is None:
        scores.pop("learned_assessments", None)
    else:
        scores["learned_assessments"] = sum("features" in r["signals"][signal] for r in rows)
        elapsed = sorted(r["costs"][signal]["elapsed_us"] / 1000 for r in rows)
        scores["ms"] = {"median": median(elapsed), "p95": elapsed[math.ceil(len(elapsed) * .95) - 1]}
        scores["cost"] = {
            k: sum(r["costs"][signal][k] for r in rows)
            for k in ("cpu_us", "elapsed_us", "pairs", "cache_hits", "tokens", "unavailable")
        }
    return scores


def report(rows):
    results = {}
    for panel in (*transfer.ALL, "pooled"):
        subset = [r for r in rows if panel == "pooled" or r["panel"] == panel]
        results[panel] = {}
        for field in ("original", "extended"):
            scores = measures(subset, field, field)
            results[panel][field] = {**scores, "gates": gate(scores)}
        changed = [r for r in subset if r["original"] != r["extended"]]
        results[panel]["transitions"] = {
            "changed": len(changed),
            "lost": sum(r["original"] == r["truth"] for r in changed),
            "recovered": sum(r["extended"] == r["truth"] for r in changed),
            "new_unsupported_matches": sum(r["extended"] == "match" != r["truth"] for r in changed),
            "lost_matches": sum(r["original"] == r["truth"] == "match" for r in changed),
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("native", type=Path)
    parser.add_argument("extended", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(evidence(args.native, args.extended)), indent=2, allow_nan=False))
