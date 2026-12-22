"""Run the unchanged host scoring rules on the assembled revisions."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "architecture-audit"))
import summarize  # noqa: E402


def supplement(data, revision):
    # Keep every record, including unsupported routes and abstentions.
    panel = (HERE / "events.json").read_bytes()
    assert hashlib.sha256(panel).hexdigest() == data["panel"]
    expected = [
        (group, question, quote, answer)
        for group, question, good, bad in json.loads(panel)
        for quote, answer in ((good, True), (bad, False))
    ]
    rows = data["rows"]
    assert len(rows) == len(expected) == 16
    counts = Counter()
    errors = []
    for index, row in enumerate(rows):
        assert (
            row["group"],
            row["objective"],
            row["quote"],
            row["expected_answer"],
        ) == expected[index]
        correct_response = row["expected_answer"]
        accepted = summarize.release(row, revision)
        # Match the original strict decision rule in paired_replay.py.
        decision = None
        if row["verifier_calls"] == 1:
            if accepted:
                decision = True
            elif (
                row.get("decline")
                and not row["published"]
                and row["status"] == "failed"
            ):
                decision = False
        counts["strict_correct"] += decision is correct_response
        counts["strict_indeterminate"] += decision is None
        if accepted != correct_response:
            errors.append(index + 1)
    elapsed = sorted(row["wall_ms"] for row in rows)
    return {
        "revision": revision,
        **summarize.grade(data, rows, False, False),
        **counts,
        "release_mismatch_rows_one_based": errors,
        "harness_ms": {
            "median": round(median(elapsed), 2),
            "p95": elapsed[math.ceil(0.95 * len(elapsed)) - 1],
        },
    }


def evaluate(folder):
    if not __debug__:
        raise RuntimeError("Scoring requires assertions")
    results = {}
    for arm, revision in [
        ("main", "037d7f37781b2b7fd56c224950f774dfc787840e"),
        ("candidate", "b3e829be6bc2e21ee52f800abd71cc19f3b566e5"),
    ]:
        for label, count in [
            ("memory", 6),
            ("imperative", 20),
            ("paired", 40),
            ("shopping", 11),
            ("paired-shopping", 40),
            ("events", 16),
        ]:
            file = folder / f"{label}-{arm}.json"
            data = json.loads(file.read_bytes())
            assert data["revision"] == revision
            assert len(data.get("rows") or data["results"]) == count
            if label == "events":
                results[file.name] = supplement(data, revision)
            else:
                results[file.name] = summarize.summarize(file)
    return results


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), sort_keys=True, indent=2))
