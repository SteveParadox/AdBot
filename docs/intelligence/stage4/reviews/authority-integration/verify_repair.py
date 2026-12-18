"""Recompute the repaired result and the separate post-review checks."""
from hashlib import sha256
import json
from pathlib import Path

from summarize import read


ROOT = Path(__file__).resolve().parent


def additional(row):
    action, condition = row["boundary"], row["condition"]
    if condition == "rollback":
        return row["sql"] and row["local"] and row["stable"] and not row["accepted"]
    if action == "recovery":
        return (row["status"] == "failed" and row["unknown"] and row["stable"]
                and not row["accepted"])
    if action == "restored_skill":
        return row["refused_stale"] and (row["restored"] if condition == "intact" else not row["selection"])
    assert action in {"agent", "research"}
    calls = 1 + int(condition == "intact")
    settled = condition != "replaced"
    return (row["accepted"] == (calls == 2) and row["charged"] == [calls, 30 * calls]
            and row["settled"] == settled and row["after"] == [calls, 30 * calls - 15 * int(settled)])


def interactions(key, records):
    entry = records[key]
    assert entry["driver"] == "interleavings.py"
    assert sha256((ROOT / entry["driver"]).read_bytes()).hexdigest() == entry["driver_sha256"]
    contents = (ROOT / (key + ".jsonl")).read_bytes()
    assert sha256(contents).hexdigest() == entry["receipt_sha256"]
    outcomes = {}
    for line in contents.splitlines():
        row = json.loads(line)
        decision = additional(row)
        assert row["passed"] == decision
        case = (row["boundary"], row["condition"])
        assert case not in outcomes
        outcomes[case] = "pass" if decision else "fail"
    assert len(outcomes) == 24 and entry["rc"] == int("fail" in outcomes.values())
    return outcomes


def paired(left, right):
    assert left.keys() == right.keys()
    assert set(left.values()) | set(right.values()) <= {"pass", "fail"}
    return {
        "n": len(left),
        "before": list(left.values()).count("pass"),
        "after": list(right.values()).count("pass"),
        "losses": [k for k in left if left[k] == "pass" and right[k] == "fail"],
    }


def main():
    before = json.loads((ROOT / "runs.json").read_text())["measurements"]
    after = json.loads((ROOT / "retest.json").read_text())["measurements"]
    assert before["candidate-regressions"]["selection"] == after["repair-regressions"]["selection"]
    for group in "abc":
        assert before["candidate-" + group]["driver_sha256"] == after["repair-" + group]["driver_sha256"]
    for suite in [before["candidate-regressions"], after["repair-regressions"]]:
        assert suite["rc"] == 0 and suite["deselected"] == 1
        assert suite["summary"]["tests"] == "341"
        assert all(suite["summary"][k] == "0" for k in ("skipped", "errors", "failures"))
    initial = paired(read(ROOT, "candidate", before), read(ROOT, "repair", after))
    followup = paired(interactions("adjacent-before", after), interactions("adjacent-after", after))
    print(json.dumps({"initial": initial, "additional": followup}, indent=2))


if __name__ == "__main__":
    main()
