"""The grader does not import the candidate or accept its verdict about correctness."""
from collections import Counter
import json
from math import ceil
from statistics import median


def latency(times):
    return {"median": median(times), "p95_nearest_rank": sorted(times)[ceil(.95 * len(times)) - 1]}


def require(condition):
    if not condition:
        raise ValueError("Invalid AdBotGym dataset or response")


def fact(expected, actual, data):
    require(actual["quality"] in {"complete", "partial"} and type(actual["facts"]) is list)
    require(len(actual["facts"]) <= 1)
    complete = actual["quality"] == "complete"
    citations = []
    same_claim = False
    if actual["facts"]:
        finding = actual["facts"][0]
        citations = finding["cite"]
        require(isinstance(citations, list) and citations and all(type(i) is str for i in citations))
        same_claim = finding["text"] == data["claim"]
    valid = set(citations) & set(expected["support"]) & set(data["cite"]) if same_claim else set()
    grounded = len(valid) == len(citations) and (not complete or len(valid) >= 2)
    return {
        "passed": complete == expected["complete"] and grounded,
        "false_complete": complete and (not expected["complete"] or not grounded),
        "requested_positive": expected["complete"],
        "supported": len(valid), "cited": len(citations),
    }


def extract(expected, actual):
    require(type(actual) is list and all(isinstance(row, dict) and type(row.get("url")) is str for row in actual))
    by_url = {r["url"]: r for r in actual}
    urls = {r["url"] for r in expected}
    matched = len(set(by_url) & urls)
    duplicates = len(actual) - len(by_url)
    fields = sum(len(r) for r in expected)
    hits = sum(by_url.get(row["url"], {}).get(k) == v for row in expected for k, v in row.items())
    return {"passed": hits == fields and not duplicates and matched == len(actual) == len(expected)
            and all(by_url[r["url"]] == r for r in expected),
            "matched": matched, "expected": len(expected), "duplicates": duplicates,
            "extraneous": len(set(by_url) - urls), "fields": fields, "correct_fields": hits}


def grade(case, reply):
    kind, expected, data = case["kind"], case["expect"], case["input"]
    row = {k: case[k] for k in ("id", "split", "kind")}
    require(type(reply) is dict and type(reply.get("elapsed_us")) is int and reply["elapsed_us"] >= 0)
    if "error" in reply:
        require(set(reply) == {"error", "elapsed_us"} and type(reply["error"]) is str)
        return {**row, "passed": False, "failure": "unavailable" if reply["error"] == "not_available" else "tool",
                "error": reply["error"]}
    require(set(reply) == {"actual", "elapsed_us"})
    actual = reply["actual"]
    if kind == "fact":
        result = fact(expected, actual, data)
    elif kind == "extract":
        result = extract(expected, actual)
    elif kind == "recall":
        require(isinstance(actual, list) and len(actual) <= 3 and all(r in data["corpus"] for r in actual))
        rank = actual.index(expected) + 1 if expected in actual else 0
        result = {"passed": rank == 1, "rank": rank}
    elif kind == "history":
        require(set(actual) == {"with", "without"} and all(type(v) is bool for v in actual.values()))
        result = {"passed": actual == expected, "without_correct": actual["without"] == expected["with"],
                  "with_correct": actual["with"] == expected["with"]}
    else:
        # In particular, boolean True must never pass an expected integer step count.
        result = {"passed": json.dumps(actual, sort_keys=True, allow_nan=False)
                  == json.dumps(expected, sort_keys=True, allow_nan=False)}
    failure = None if result["passed"] else "false_complete" if result.get("false_complete") else kind
    return {**row, **reply, **result, "failure": failure}


def summarize(rows):
    # No overall intelligence score. Accuracy denominators include unavailable cases.
    by_kind = {}
    for kind in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == kind]
        metric = {"passed": sum(r["passed"] for r in group), "total": len(group)}
        unavailable = Counter(r["failure"] for r in group if r["failure"] in {"tool", "unavailable"})
        if unavailable:
            metric["incomplete"] = dict(unavailable)
        else:
            times = [r["elapsed_us"] for r in group]
            metric["duration_us"] = latency(times)
            if kind == "fact":
                for key in ("false_complete", "requested_positive", "supported", "cited"):
                    metric[key] = sum(r[key] for r in group)
                metric["false_complete_rate"] = metric["false_complete"] / len(group)
                metric["citation_precision"] = metric["supported"] / metric["cited"] if metric["cited"] else None
            elif kind == "extract":
                for key in ("matched", "expected", "duplicates", "extraneous", "fields", "correct_fields"):
                    metric[key] = sum(r[key] for r in group)
                metric["field_accuracy"] = metric["correct_fields"] / metric["fields"]
                metric["coverage"] = metric["matched"] / metric["expected"]
            elif kind == "history":
                for key in ("with_correct", "without_correct"):
                    metric[key] = sum(r[key] for r in group)
            elif kind == "recall":
                metric["recall_at_3"] = sum(bool(r["rank"]) for r in group) / len(group)
                metric["mrr_at_3"] = sum(1 / r["rank"] for r in group if r["rank"]) / len(group)
        by_kind[kind] = metric
    return by_kind


def paired(before, after):
    require([r["id"] for r in before] == [r["id"] for r in after] and bool(before))
    require(len({r["id"] for r in before}) == len(before))
    missing = {"environment", "unavailable", "setup_or_teardown", "tool"}
    return {
        "regressions": [a["id"] for a, b in zip(before, after) if a["passed"] and not b["passed"]],
        "improvements": [a["id"] for a, b in zip(before, after)
                         if not a["passed"] and b["passed"] and a["failure"] not in missing],
        "added_coverage": [a["id"] for a, b in zip(before, after) if a.get("error") == "not_available" and b["passed"]],
        "candidate_failures": [r["id"] for r in after if not r["passed"]],
        "baseline_errors": [r["id"] for r in before if r["failure"] in missing and r.get("error") != "not_available"],
    }
