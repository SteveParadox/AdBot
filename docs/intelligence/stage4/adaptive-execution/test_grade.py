"""Confirm that altered receipts and source material fail the trace grader."""
from copy import deepcopy
import json
from pathlib import Path
import runpy


def test_controls():
    root = Path(__file__).resolve().parent
    validate = runpy.run_path(str(root / "grade.py"))["validate"]
    count = 0
    for path in ("baseline.jsonl", "candidate.jsonl"):
        for row in map(json.loads, (root / path).read_text().splitlines()):
            if not row["verified"]:
                continue
            assert validate(row)
            for key, value in {"quote": "Changed", "path": "/other", "step": 99, "status": "candidate",
                               "id": "invented"}.items():
                other = deepcopy(row)
                other["audit"]["evidence"][0][key] = value
                assert not validate(other)
            other = deepcopy(row)
            other["audit"]["observations"][-2]["after"]["status"] = 404
            assert not validate(other)
            other = deepcopy(row)
            other["audit"]["checks"][0]["evidence_ids"] = ["missing"]
            assert not validate(other)
            count += 7
    assert count == 56


if __name__ == "__main__":
    test_controls()
