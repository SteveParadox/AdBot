"""Score complete matched traces without importing the application."""
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import statistics
import sys


HERE = Path(__file__).resolve().parent
ARITHMETIC_ONLY = {"o21", "o22", "o23", "o24"}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(hits, total):
    z = 1.959963984540054
    p, term = hits / total, z * z / total
    error = math.sqrt(term * (p * (1 - p) + term / 4))
    return [round((p + term / 2 + sign * error) / (1 + term), 5) for sign in (-1, 1)]


def metrics(rows, labels, browser, counts):
    correct = {}
    missing, false, denied = [], [], []
    passed = 0
    for row in rows:
        key = row["key"]
        # The DOM collector deduplicates equal quotations. The production
        # coordinator keeps two-observation reviews inline on both arms.
        expected = counts[key] if browser else 3
        delegated = row["parallel"] and expected > 2
        require(row["mode"] == ("paired" if delegated else "inline"), "mode mismatch")
        require(row["observations"] == expected and row["roles"][:2] == ["analyst", "critic"], "missing review")
        require(row["units"] == (len(row["roles"]) if delegated else 0), "wrong delegation charge")
        if browser:
            ran = row["all_observed"] and row["visits"] == 1
            accepted = row["published"] or row["status"] == "completed"
            verified = (row["literal"] and row["published"] and row["status"] == "completed"
                        and row["retained_claims"] == 1 and not row["vetoes"])
            withheld = not accepted and row["vetoes"] > 0 and not row["literal"]
        else:
            ran = True
            accepted = row["accepted"]
            require(accepted == (not row["vetoes"] and not row["findings"]), "inconsistent findings")
            verified = accepted
            withheld = not accepted
        ok = ran and (verified if labels[key] else withheld)
        if not ran:
            missing.append(key)
        if labels[key] and not verified:
            denied.append(key)
        if not labels[key] and accepted:
            false.append(key)
        passed += int(ok)
        correct[key] = correct.get(key, True) and ok
    distinct, n = sum(correct.values()), len(correct)
    result = {
        "correct": passed, "attempts": len(rows), "distinct": n, "consistently_correct": distinct,
        "descriptive_wilson_95": interval(distinct, n),
        "unobserved_control": missing, "false_accepts": false, "missed_positives": denied,
        "negative_attempts": sum(not labels[row["key"]] for row in rows),
        "positive_attempts": sum(labels[row["key"]] for row in rows),
        "delegated_units": sum(r["units"] for r in rows),
        "delegated_reviews": sum(r["mode"] == "paired" for r in rows),
        "peak_state_bytes": max(r["state_bytes"] for r in rows),
    }
    for k in ("elapsed_ms", "cpu_ms"):
        samples = sorted(row[k] for row in rows)
        require(all(math.isfinite(value) and value > 0 for value in samples), "invalid duration")
        result[k] = {"median": round(statistics.median(samples), 4), "p95": samples[math.ceil(.95 * len(samples)) - 1]}
    if browser:
        result.update(fixture_calls=sum(len(row["calls"]) for row in rows),
                      provider_payload_bytes=sum(c["payload_bytes"] for row in rows for c in row["calls"]),
                      visits=sum(row["visits"] for row in rows), steps=sum(len(row["steps"]) for row in rows))
    return result


def grade(path):
    for line in (HERE / "INPUTS").read_text().splitlines():
        sha, filename = line.split()
        require(digest(HERE / filename) == sha, "changed " + filename)
    cases = [json.loads(line) for line in (HERE / "cases.jsonl").read_text().splitlines()]
    labels = json.loads((HERE / "labels.json").read_text())
    require(set(labels) == {r["key"] for r in cases} and len(labels) == len(cases), "invalid cases")
    trace = json.loads(path.read_text())
    require(trace["probe_sha256"] == digest(HERE / "probe.py"), "harness mismatch")
    require(trace["inputs_sha256"] == digest(HERE / "cases.jsonl"), "input mismatch")
    require(not any(trace[k] for k in ("inference_usd", "provider_tokens", "provider_calls")), "not offline")
    browser = "browser" in trace
    rows = trace["browser" if browser else "reviews"]
    keys = [item["key"] for item in cases if not browser or item["browser"]]
    expected = set(product(keys, [False, True], range(1 if browser else 3)))
    actual = {(r["key"], r["parallel"], r["trial"]) for r in rows}
    require(actual == expected and len(rows) == len(expected), "missing or duplicated episode")
    result = {"trace_sha256": digest(path), "revision": trace["revision"], "peak_rss_kib": trace["peak_rss_kib"]}
    counts = {item["key"]: len(set(item["observations"])) for item in cases}
    for mode in ("inline", "paired"):
        result[mode] = metrics([row for row in rows if row["parallel"] == (mode == "paired")],
                               labels, browser, counts)
    if not browser:
        graph = trace["graph"]
        require({r["key"] for r in graph} == set(labels) and len(graph) == len(labels), "incomplete graph")
        tested = [row for row in graph if row["key"] not in ARITHMETIC_ONLY]
        errors = [row["key"] for row in tested if row["fact_retained"] != labels[row["key"]]
                  or bool(row["disputed"]) == labels[row["key"]]]
        result["reconciliation"] = {"wrong": errors, "n": len(tested), "correct": len(tested) - len(errors)}
    return result


if __name__ == "__main__":
    print(json.dumps({Path(p).name: grade(Path(p)) for p in sys.argv[1:]}, indent=2, sort_keys=True))

