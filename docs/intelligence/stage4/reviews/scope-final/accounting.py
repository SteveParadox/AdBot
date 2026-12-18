"""Account for all jobs in the disclosed worker review, including setup and replays."""
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys


def summarize(rows):
    elapsed = sorted(r["elapsed_ms"] for r in rows)
    assert all(r["status"] == "completed" and not r["unexpected"] for r in rows)
    assert all(len(r["calls"]) == r["usage"]["model_calls"] for r in rows)
    # Attempt accounting happens before the document cache lookup. A same-conversation
    # budget revision can consult both cached offers without issuing new HTTP GETs.
    assert all(r["searches"] == r["usage"]["search_requests"] for r in rows)
    assert all(len(r["documents"]) <= r["usage"]["pages_attempted"] for r in rows)
    return {
        "jobs": len(rows),
        "calls": sum(len(r["calls"]) for r in rows),
        "input_bytes": sum(r["input_bytes"] for r in rows),
        "output_bytes": sum(r["output_bytes"] for r in rows),
        "simulated_tokens_charged": sum(r["usage"]["tokens_charged"] for r in rows),
        "page_attempts": sum(r["usage"]["pages_attempted"] for r in rows),
        "fixture_document_gets": sum(len(r["documents"]) for r in rows),
        "attempts_without_get": [r.get("code") for r in rows
                                 if len(r["documents"]) < r["usage"]["pages_attempted"]],
        "search_requests": sum(r["usage"]["search_requests"] for r in rows),
        "cpu_ms": round(sum(r["cpu_ms"] for r in rows), 3),
        "median_ms": round(median(elapsed), 3),
        "p95_ms": elapsed[ceil(.95 * len(elapsed)) - 1],
    }


def account(root):
    def read(name):
        return [json.loads(s) for s in (root / name).read_text().splitlines()]

    scored = ["cross", "check2", "transfer", "records", "prose"]
    groups = {name: read(name + ".jsonl") for name in scored}
    primary = [r for name in scored for r in groups[name]]
    groups["preparation"] = [r["initial"] for r in primary if "initial" in r]
    for name in ("memory", "carryover"):
        groups[name] = [job for row in read(name + ".jsonl") for job in (row["first"], row)]
    groups["diagnostic_replays"] = read("trace-interval.ndjson")
    assert len({r["revision"] for r in primary}) == 1
    return {
        "reviewed_revision": primary[0]["revision"],
        "unique_scored_identifiers": len({r["code"] for r in primary}),
        "scored": summarize(primary),
        "all": summarize([r for rows in groups.values() for r in rows]),
        "arms": {name: summarize(rows) for name, rows in groups.items()},
    }


if __name__ == "__main__":
    print(json.dumps(account(Path(sys.argv[1])), indent=2, sort_keys=True))
