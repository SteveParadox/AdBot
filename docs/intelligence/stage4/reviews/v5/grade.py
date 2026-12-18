"""Grade a matching probe.py output without importing any candidate code."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

FILE = Path(__file__).with_name("cases.tsv")
DIGEST = "11280c61f88fb96e023ce94d075b6abce2912cda63b75c37676ee125097302b6"


def grade(raw):
    assert sha256(FILE.read_bytes()).hexdigest() == DIGEST
    with FILE.open() as handle:
        cases = list(csv.DictReader(handle, delimiter="\t"))
    assert sorted(row["index"] for row in raw["items"]) == list(range(len(cases)))
    classes = ("match", "nonmatch", "unknown")
    counts = Counter()
    errors = []
    for row in raw["items"]:
        expected = cases[row["index"]]["answer"]
        assert expected == row["answer"] and row["prediction"] in classes
        counts[expected, row["prediction"]] += 1
        if row["prediction"] != expected:
            errors.append(row["index"])
    summary = {}
    for k in classes:
        actual = sum(counts[k, p] for p in classes)
        predicted = sum(counts[p, k] for p in classes)
        summary[k] = {"expected": actual, "predicted": predicted,
                      "correct": counts[k, k], "f1": round(2 * counts[k, k] / (actual + predicted), 5)}
    return {
        "correct": len(cases) - len(errors),
        "count": len(cases),
        "macro_f1": round(sum(r["f1"] for r in summary.values()) / len(summary), 4),
        "by_label": summary,
        "wrong_inclusions": sum(counts[k, "match"] for k in classes if k != "match"),
        "wrong_inclusion_indices": [r["index"] for r in raw["items"] if r["index"] in errors and r["prediction"] == "match"],
        "errors": errors,
        "invoice": {k: sum(g.get("offline_semantics", {}).get(k, 0) for g in raw["groups"])
                    for k in ("pairs", "cache_hits", "tokens", "cpu_ms", "elapsed_ms", "unavailable")},
    }


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(json.dumps(grade(json.loads(Path(path).read_text())), indent=2))
