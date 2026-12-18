"""Recheck all reviewed facts under the same simulated favorable verifier."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from imperative_coverage import revision, trial  # noqa: E402

PIN = "3110730b00b7c65a07da3f266d6cab9d00e5c58e419ae9d7bd38461c80b5a168"


def cases():
    panel = (HERE / "paired-objectives.json").read_bytes()
    if hashlib.sha256(panel).hexdigest() != PIN:
        raise ValueError("Evaluation panel changed")
    groups = json.loads(panel)["cases"]
    if len(groups) != 20 or len({question for _, question, *_ in groups}) != 20:
        raise ValueError("Missing or duplicate objective")
    for domain, question, affirmative, counter in groups:
        for quote, expected in ((affirmative, True), (counter, False)):
            yield domain, question, quote, expected


def evaluate():
    results = []
    for domain, question, quote, expected in cases():
        started = perf_counter()
        row = asyncio.run(trial(question, quote, expected, include_research=True))
        # The pre-upgrade worker has no objective_outcome projection.
        released = (row["published"] and row["goal_verified"] and (
            row["outcome"] == "verified_complete" or (
                revision == "ff02191853056399a96a5e8b033ed2bd6a4c2821" and row["outcome"] is None)))
        decision = None
        if row["verifier_calls"] == 1:
            if released and row["status"] == "completed":
                decision = True
            elif row.get("decline") and not row["published"] and row["status"] == "failed":
                decision = False
        results.append({**row, "group": domain, "released": released, "decision": decision,
                        "correct": decision is expected, "wall_ms": round((perf_counter()-started)*1000, 2)})
    return results


if __name__ == "__main__":
    print(json.dumps({"revision": revision, "panel": PIN, "rows": evaluate()}, indent=2))
