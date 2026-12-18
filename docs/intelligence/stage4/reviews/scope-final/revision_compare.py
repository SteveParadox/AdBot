"""Compare fixed-input revisions without pooling duplicate provider arms."""
from pathlib import Path
from collections import Counter
import csv
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from accounting import account  # noqa: E402
from grade import grade  # noqa: E402
from memory_grade import summarize as memory  # noqa: E402
from pair import compare, read  # noqa: E402
from sensitivity import interval  # noqa: E402
from transfer_memory_grade import summarize as carryover  # noqa: E402


def receipt_check(path):
    """Post-trial consistency only. An exact price citation can still contradict prose."""
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    counters = Counter()
    exceptions = []
    for row in rows:
        cited = [p for p in row["products"] if p["cited"]]
        counters["selected_offers"] += len(cited)
        counters["selected_binding_matches"] += sum(p["bound"] for p in cited)
        counters["selected_distinct_sources"] += len({p["source"] for p in cited})
        counters["requests_with_no_selected_offer"] += int(not cited)
        counters["unresolved_requests"] += row["outcome"] == "unresolved"
        full = row["outcome"] == "verified_complete"
        if (row["credited"] != len(cited) or not all(p["bound"] for p in cited)
                or len({p["source"] for p in cited}) != len(cited)
                or full != row["complete"] or full != (row["quality"] == "complete")
                or full != (row["missing"] == []) or full and row["credited"] < row["minimum"]):
            exceptions.append(row["code"])
    return {"checks": counters, "exceptions": exceptions}


def summarize(directory):
    outcomes = {}
    labels_by_code = {}
    panels = {}
    receipts = {}
    paired = []
    for name in ("cross", "check2", "transfer", "records", "prose"):
        labels = HERE / "expected.tsv" if name in ("records", "prose") else HERE / name / "expected.tsv"
        with labels.open() as source:
            labels_by_code.update({row["code"]: row["whole"] == "1"
                                   for row in csv.DictReader(source, delimiter="\t")})
        counts = grade(directory / (name + ".jsonl"), labels)
        receipts[name] = receipt_check(directory / (name + ".jsonl"))
        panels[name] = counts["verdicts"]
        by_code = {c: key for key, ids in counts["codes"].items() for c in ids}
        for code, key in by_code.items():
            if code in outcomes:
                assert name == "prose" and code.startswith("S")
                if outcomes[code] != key:
                    paired.append(code)
            else:
                outcomes[code] = key
    assert outcomes.keys() == labels_by_code.keys()
    # Count the structured arm once. Never choose the more favorable of the two arms.
    applicable = sum(labels_by_code.values())
    adverse = len(labels_by_code) - applicable
    positive = sum(x == "verified" for x in outcomes.values())
    protected = sum(x == "protected" for x in outcomes.values())
    false = sum(x == "false_accept" for x in outcomes.values())
    return {
        "primary_arm": "records",
        "unique_disclosed_inputs": len(outcomes),
        "arm_disagreements": paired,
        "positive_complete": positive,
        "positive_cases": applicable,
        "adverse_cases": adverse,
        "adverse_withheld": protected,
        "adverse_confirmed": false,
        "unexercised_or_unsupported": [code for code, x in outcomes.items()
                                      if x in ("unsupported", "not_exercised")],
        "illustrative_wilson_95_adverse_confirmed": interval(false, adverse),
        "illustrative_wilson_95_positive_complete": interval(positive, applicable),
        "arms": panels,
        "receipts": receipts,
        "usage": account(directory)["scored"],
    }


def preparation_changes(before, after):
    """Keep preparation findings visible but outside the registered final-request grades."""
    first, second = read(before), read(after)
    changes = {}
    fields = ("complete", "quality", "outcome", "credited", "missing", "observed", "claims", "semantic", "calls")
    for code, record in first.items():
        if "initial" not in record:
            continue
        a, b = record["initial"], second[code]["initial"]
        diff = {f: [a[f], b[f]] for f in fields if a[f] != b[f]}
        if diff:
            changes[code] = diff
    return changes


def matched(before, after):
    pairs = {}
    setup = {}
    for name in ("cross", "check2", "transfer", "records", "prose"):
        pairs[name] = compare(before / (name + ".jsonl"), after / (name + ".jsonl"))
        setup[name] = preparation_changes(before / (name + ".jsonl"), after / (name + ".jsonl"))
    return {
        "before": summarize(before),
        "after": summarize(after),
        "paired": pairs,
        "preparation_changes": setup,
        "same_memory_decisions": memory(before / "memory.jsonl") == memory(after / "memory.jsonl"),
        "same_carryover_decisions": carryover(before / "carryover.jsonl") == carryover(after / "carryover.jsonl"),
    }


if __name__ == "__main__":
    print(json.dumps(matched(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True, indent=2))
