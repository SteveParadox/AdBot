"""Compare fixed-input revisions without pooling duplicate provider arms."""
from pathlib import Path
import csv
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from accounting import account  # noqa: E402
from grade import grade  # noqa: E402
from memory_grade import summarize as memory  # noqa: E402
from pair import compare  # noqa: E402
from sensitivity import interval  # noqa: E402
from transfer_memory_grade import summarize as carryover  # noqa: E402


def summarize(directory):
    outcomes = {}
    labels_by_code = {}
    panels = {}
    paired = []
    for name in ("cross", "check2", "transfer", "records", "prose"):
        labels = HERE / "expected.tsv" if name in ("records", "prose") else HERE / name / "expected.tsv"
        with labels.open() as source:
            labels_by_code.update({row["code"]: row["whole"] == "1"
                                   for row in csv.DictReader(source, delimiter="\t")})
        counts = grade(directory / (name + ".jsonl"), labels)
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
        "usage": account(directory)["scored"],
    }


def matched(before, after):
    pairs = {}
    for name in ("cross", "check2", "transfer", "records", "prose"):
        pairs[name] = compare(before / (name + ".jsonl"), after / (name + ".jsonl"))
    return {
        "before": summarize(before),
        "after": summarize(after),
        "paired": pairs,
        "same_memory_decisions": memory(before / "memory.jsonl") == memory(after / "memory.jsonl"),
        "same_carryover_decisions": carryover(before / "carryover.jsonl") == carryover(after / "carryover.jsonl"),
    }


if __name__ == "__main__":
    print(json.dumps(matched(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True, indent=2))
