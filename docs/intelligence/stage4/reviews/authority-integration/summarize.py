"""Recheck all decisions by effect and stored state. No imports from the application."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def check(row):
    phase, change = row["boundary"], row["condition"]
    if "skipped" in row:
        assert row["skipped"] == "no_interface" and "passed" not in row
        return "unavailable"
    if phase.endswith("_settle"):
        expected = [1, 30] if change in {"job_expiry", "replaced"} else [1, 15]
        valid = row["after"] == expected
    elif phase in {"skill_owners", "management"}:
        assert len(row["checks"]) == (4 if phase == "skill_owners" else 7)
        valid = all(value is True for value in row["checks"].values())
    elif phase == "prior_hints":
        valid = row["accepted"] == (change in {"intact", "other_erase"})
    elif phase.startswith("mapping_"):
        valid = row["admitted"] == (change == "intact")
    else:
        healthy = change == "intact"
        initial, allowed = {
            "agent": ([0, 0], [1, 30]),
            "research": ([0, 0], [1, 30]),
            "specialist": ([0], [2]),
            "reservation": ([], ["reserved"]),
            "handoff": (["reserved"], ["in_flight"]),
        }[phase]
        assert row["before"] == initial
        valid = row["admitted"] == healthy and row["after"] == (allowed if healthy else initial)
    assert valid == row["passed"]
    return "pass" if valid else "fail"


def read(root, arm, records):
    decisions = {}
    for letter, count in zip("abc", (36, 36, 7), strict=True):
        key = f"{arm}-{letter}"
        receipt = (root / f"{key}.jsonl").read_bytes()
        run = records[key]
        assert sha256(receipt).hexdigest() == run["receipt_sha256"]
        assert sha256((root / run["driver"]).read_bytes()).hexdigest() == run["driver_sha256"]
        assert len(receipt.splitlines()) == count
        valid = True
        for line in receipt.splitlines():
            row = json.loads(line)
            case = f'{row["boundary"]}.{row["condition"]}'
            assert case not in decisions
            decisions[case] = check(row)
            valid = valid and decisions[case] != "fail"
        assert int(not valid) == run["rc"]
    return decisions


def report():
    root = Path(__file__).resolve().parent
    records = json.loads((root / "runs.json").read_text())["measurements"]
    arms = {name: read(root, name, records) for name in ("main", "candidate")}
    assert arms["main"].keys() == arms["candidate"].keys()
    matched = [k for k in arms["main"] if all(arm[k] != "unavailable" for arm in arms.values())]
    return {
        "totals": {k: Counter(v.values()) for k, v in arms.items()},
        "matched": {k: Counter(v[i] for i in matched) for k, v in arms.items()},
        "changes": {i: [v[i] for v in arms.values()] for i in matched if len({v[i] for v in arms.values()}) > 1},
        "remaining": [i for i, result in arms["candidate"].items() if result == "fail"],
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
