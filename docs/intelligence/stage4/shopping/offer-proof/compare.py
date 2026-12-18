"""Summarize released worker projections. The external graders determine all verdicts."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median


# The simulated provider reports fixed token quantities on every response.
PROMPT, COMPLETION = 160, 96


def rate(successes, attempts):
    """Wilson score interval, illustrative for these small clustered controls."""
    z = 1.959963984540054
    p = successes / attempts
    mean = (p + z * z / (2 * attempts)) / (1 + z * z / attempts)
    half = z * sqrt((p * (1 - p) + z * z / (4 * attempts)) / attempts) / (1 + z * z / attempts)
    return {"count": successes, "n": attempts,
            "wilson_95_percent": [round(max(0.0, mean - half) * 100, 1), round(min(1.0, mean + half) * 100, 1)]}


def projection(directory, arm):
    raw = (directory / f"{arm}.jsonl").read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    grades = json.loads((directory / f"{arm}.json").read_bytes())
    assert len({r["revision"] for r in rows}) == 1
    index = {r["code"]: r for r in rows}
    assert len(index) == len(rows)
    assert not any(r["unexpected"] for r in rows)
    return index, grades, sha256(raw).hexdigest()


def worker(directory, arm, original):
    records, grades, digest = projection(directory, arm)
    codes = {code: verdict for verdict, keys in grades["codes"].items() for code in keys}
    assert set(records) == set(codes)
    counts = Counter(codes.values())
    assert counts == grades["verdicts"] and len(records) == grades["final_requests"]
    assert {r["revision"] for r in records.values()} == {grades["revision"]}
    if original is not None:
        assert set(original) == set(codes)
    traces = list(records.values())
    verified = counts["verified"]
    calls = sum(len(r["calls"]) for r in traces)
    assert calls == grades["model_calls"]
    assert all(len(r["calls"]) == r["usage"]["model_calls"] for r in traces)
    assert all(r["usage"]["tokens_charged"] == len(r["calls"]) * (PROMPT + COMPLETION) for r in traces)
    latency = sorted(r["elapsed_ms"] for r in traces)
    positive = grades["expected_positive"]
    output = {
        "revision": grades["revision"],
        "raw_sha256": digest,
        "preparatory_requests": grades["preparatory_requests"],
        "final_requests": len(records),
        "verdicts": dict(counts),
        "by_constraint": grades["by_constraint"],
        "valid_complete": rate(verified, positive),
        "adverse_false_complete": rate(counts["false_accept"], len(records) - positive),
        "wall_ms": {"median": median(latency), "p95_nearest_rank": latency[ceil(.95 * len(records)) - 1]},
        "sum_cpu_ms": round(sum(t["cpu_ms"] for t in traces), 3),
        "scripted_calls": calls,
        "scripted_calls_per_valid_completion": calls / verified if verified else None,
        "simulated_input_tokens": PROMPT * calls,
        "simulated_output_tokens": COMPLETION * calls,
        "internal_token_charges": sum(t["usage"]["tokens_charged"] for t in traces),
        "token_charges_per_valid_completion": (
            sum(t["usage"]["tokens_charged"] for t in traces) / verified if verified else None),
        "request_bytes": sum(t["input_bytes"] for t in traces),
        "response_bytes": sum(t["output_bytes"] for t in traces),
        "pages_attempted": sum(t["usage"]["pages_attempted"] for t in traces),
        "semantic_entries": sum(len(t["semantic"]) for t in traces),
        "semantic_entries_per_job": {key: len(row["semantic"]) for key, row in records.items()},
        "semantic_entries_per_preparation": {
            key: len(row["initial"]["semantic"]) for key, row in records.items() if "initial" in row
        },
        "adverse_given_two_offers": len(grades["two_credited_on_adverse"]),
        "unexpected_transport": grades["unexpected_transport"],
    }
    if original is not None:
        output["changes_from_baseline"] = {
            code: [original[code], current] for code, current in codes.items() if current != original[code]
        }
    return output, codes


def summarize(directories):
    series = []
    reference = {}
    for directory in directories:
        result = {}
        revisions = set()
        for arm in ("records", "prose", "transfer", "check2", "cross"):
            if arm not in {"records", "prose"} and not (directory / f"{arm}.jsonl").exists():
                continue
            result[arm], labels = worker(directory, arm, reference.get(arm))
            result[arm]["first_panel_revision"] = arm not in reference
            reference.setdefault(arm, labels)
            revisions.add(result[arm]["revision"])
        pairs, grades, digest = projection(directory, "memory")
        revisions.update(pair["revision"] for pair in pairs.values())
        assert len(revisions) == 1 and set(grades["each"]) == set(pairs)
        result["memory"] = {"raw_sha256": digest, "paired_trials": len(pairs), **grades}
        if (directory / "carryover.jsonl").exists():
            pairs, grades, digest = projection(directory, "carryover")
            assert set(pairs) == set(grades) and {pair["revision"] for pair in pairs.values()} == revisions
            result["carryover"] = {"raw_sha256": digest, "paired_trials": len(pairs), "each": grades}
        series.append(result)
    return {"protocol": "scope-final", "version": 1, "paired_revisions": series}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directories", type=Path, nargs="+", help="Baseline directory followed by released retests")
    print(json.dumps(summarize(parser.parse_args().directories), sort_keys=True, indent=2))
