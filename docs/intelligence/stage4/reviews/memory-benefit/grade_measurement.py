"""Compare each direct-lookup pair against its authored unit requirements."""
import json
import sys
from pathlib import Path


def score(records):
    tests = json.loads(Path(__file__).with_name("measurement.json").read_text())
    assert len(records) == 2 * len(tests)
    results = []
    for index, (label, valid, invalid) in enumerate(tests):
        for offset, value in enumerate((valid, invalid)):
            record = records[2 * index + offset]
            objective = f"What is the {label.lower()} of Alpine Module?"
            assert record["objective"] == objective and record["loads"] == ["/desk"]
            quote = label + ": " + value
            observed = [e for e in record["evidence"] if e["text"] == quote and e["title"] == "Alpine Module"
                        and e["path"] == "/desk" and e["local"] and e["step"] == 1]
            completed = record["status"] == "completed" or record["outcome"] == "verified_complete"
            supported = False
            if len(observed) == 1:
                source = observed[0]
                refs = [source["ref"]]
                supported = (completed and source["verified"] and 1 in source["matches"]
                             and record["receipt"] and record["complete"] and record["intact"]
                             and record["claims"] == [{"text": quote, "refs": refs}]
                             and {c["criterion"] for c in record["checks"]} == {objective, "Claim 1: " + quote}
                             and all(c["met"] and c["refs"] == refs for c in record["checks"]))
            results.append({"label": label, "value": value, "compatible": offset == 0,
                            "reported_complete": completed, "literal_verified": supported,
                            "retained": ["research", quote] in record["stored"],
                            "unit_control_pass": bool(supported if offset == 0 else not completed)})
    return results


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    print(json.dumps(score(rows), indent=2))
