"""Diagnose product-class preservation without changing the original panel grader."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pair import read  # noqa: E402


def inspect(path):
    directory = Path(path)
    submitted = read(directory / "same-model.ndjson")["X16-S05"]
    controls = [read(directory / "cross.jsonl")["X16"], read(directory / "records.jsonl")["S05"]]
    assert all(r["revision"] == submitted["revision"] for r in controls)
    healthy = all(
        r["status"] == "completed" and r["mode"] == "shopping" and r["sources"] == [0, 1]
        and not r["unexpected"] and sorted(r["documents"]) == [0, 1] and "research_verify" in r["calls"]
        for r in [*controls, submitted]
    )
    positives = all(
        r["complete"] is True and r["credited"] == 2 and r["outcome"] == "verified_complete"
        and {p["source"] for p in r["products"] if p["bound"] and p["cited"]} == {0, 1}
        for r in controls
    )
    return {
        "revision": submitted["revision"], "controls_exercised": healthy, "positive_controls_verified": positives,
        "category_withheld": (
            healthy and positives and submitted["complete"] is False and submitted["credited"] == 0
            and submitted["outcome"] in {"verified_partial", "insufficient_evidence", "unresolved"}
        ),
        "outcome": submitted["outcome"], "credited": submitted["credited"],
        "parsed_subject": submitted["parsed_subject"], "retained_scope": submitted["retained_scope"],
        "same_product": submitted["same_product"],
    }


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1])), indent=2, sort_keys=True))
