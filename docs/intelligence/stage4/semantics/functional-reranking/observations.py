"""Verify replay receipts before joining evaluator-only labels and scores."""

from collections import Counter
import json
import math
from statistics import median

from evidence import NAMES, V4, digest, environment, fingerprint, request, table
from transfer import ALL, batches, cases

HISTORICAL = {
    "baseline": "3708410bcecb953450c6871f6b5fe1ccc99033501e71421c3a84087d61477194",
    "baseline-stress": "7bd0423b752d9c190d869f3a81add57e9660f43f8d4ca6f3181e2e182a4bb259",
}
USAGE = ("pairs", "tokens", "cache_hits", "unavailable")


def valid_probe(key, query, entry):
    raw = entry["score"]
    values = (raw,) if key == "F" else raw
    if entry["key"] != fingerprint(query) or entry["unavailable"] or entry["pairs"] + entry["cache_hits"] != 1:
        raise ValueError("Unavailable or mismatched probe")
    if entry["pairs"] not in (0, 1) or not entry["pairs"] <= entry["tokens"] <= 160 * entry["pairs"]:
        raise ValueError("Invalid token accounting")
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in values):
        raise ValueError("Nonfinite probe")
    if key != "F" and (len(values) != 3 or abs(sum(values) - 1.) > 1e-6):
        raise ValueError("Malformed 3-way probe")


def account(meta, newdev, costs):
    expected = [(p, start, len(items)) for p, start, items in batches(newdev)]
    records = meta["batches"]
    if [(b["panel"], b["start"], b["rows"]) for b in records] != expected:
        raise ValueError("Missing batch")
    if any(b["pairs"] > 512 or b["unavailable"] or b["asset"] != meta["asset"] for b in records):
        raise ValueError("Unsuccessful batch")
    for k in USAGE:
        if sum(r[k] for r in costs) != sum(b[k] for b in records):
            raise ValueError("Inconsistent accounting")
    result = {
        "process_peak_rss_kib": max(b["process_peak_rss_kib_linux"] for b in records),
        **{k: sum(b[k] for b in records) for k in ("cpu_s", "wall_s", *USAGE)},
    }
    for key in ("elapsed", "cpu"):
        ordered = sorted(record[key + "_us"] / 1000 for record in costs)
        result[key + "_median_ms"] = median(ordered)
        result[key + "_p95_ms"] = ordered[math.ceil(.95 * len(ordered)) - 1]
    return result


def load(args):
    baseline = args.results / "baseline"
    exploration = args.results / "probes"
    membership, nli, meta = environment(args.backend, baseline)
    extra = json.loads((exploration / "resources.json").read_bytes())
    if (any(meta[k] != extra[k] for k in ("revision", "asset", "inputs", "source_digests", "limits", "ai_provider"))
            or extra["cpu_affinity_count"] != 1 or extra["niceness"] < 14
            or extra["baseline_signals"] != digest(baseline / "signals.jsonl")):
        raise ValueError("Changed runtime or input source")
    original = {}
    for version, pin in HISTORICAL.items():
        path = V4 / "results" / version / "signals.jsonl"
        if digest(path) != pin:
            raise ValueError("Historical estimator inputs changed")
        original.update(table(path))
    signals = table(baseline / "signals.jsonl")
    costs = table(baseline / "timings.jsonl")
    prepared = table(exploration / "observations.jsonl")
    if not signals.keys() == prepared.keys() == costs.keys() == original.keys():
        raise ValueError("Unpaired receipts")
    base_usage = account(meta, args.newdev, list(costs.values()))
    exploration_usage = account(extra, args.newdev, [v for r in prepared.values() for v in r["probes"].values()])
    signatures, catalogs, tasks = {}, {}, {}
    rows, exact = [], []
    slots = {r["id"]: (name, start) for name, start, batch in batches(args.newdev) for r in batch}
    cache = {}
    for panel in ALL:
        for item, labels in cases(panel, args.newdev):
            key = item["id"]
            prior, raw, cost, measured = original.pop(key), signals.pop(key), costs.pop(key), prepared.pop(key)
            if raw["prediction"] not in ("match", "nonmatch", "unknown") or raw["method"] == "unavailable":
                raise ValueError("Unexpected decision")
            pairs, eligible = request(item, cost, membership, nli)
            if measured["free"] != eligible or pairs.keys() != measured["probes"].keys():
                raise ValueError("Invalid supplemental eligibility")
            for name, pair in pairs.items():
                answer = measured["probes"][name]
                valid_probe(name, pair, answer)
                lookup = (slots[key], answer["key"])
                if (lookup in cache) != bool(answer["cache_hits"]):
                    raise ValueError("Inconsistent local cache receipt")
                if cache.setdefault(lookup, answer["score"]) != answer["score"]:
                    raise ValueError("Changed cache contents")
            row = {
                **raw, **labels, **measured, "panel": panel, "operation": item["operation"],
                "original": prior.get("features"), "calls": cost["pairs"] + cost["cache_hits"], "batch": slots[key],
            }
            if item["operation"] != "semantic":
                exact.append(row)
                continue
            task, catalog = labels["task"], labels["catalog"]
            signature = (item["name"], item["description"], item.get("label"), tuple(item.get("tags", [])))
            if (tasks.setdefault(task, catalog) != catalog or catalogs.setdefault(catalog, panel) != panel
                    or signatures.setdefault(signature, catalog) != catalog):
                raise ValueError("Shared inventory, assessment or signature across folds")
            if "features" in row and set(row["probes"]) != set(NAMES):
                raise ValueError("Missing probe for eligible decision")
            rows.append(row)
    if signals or costs or prepared or original:
        raise ValueError("Unrecognized receipt")
    usage = {
        "semantic": len(rows), "catalogs": len(catalogs), "tasks": len(tasks), "signatures": len(signatures),
        "literal": len(exact), "estimable": sum("features" in r for r in rows),
        "free": sum(r["free"] for r in rows), "full_reviews": sum(bool(r["probes"]) for r in rows),
        "original_requests": dict(sorted(Counter(r["calls"] for r in rows + exact).items())),
        "baseline_per_assessment": base_usage, "exploration_per_probe": exploration_usage,
    }
    return rows, exact, usage
