"""Require the specified interruption points before interpreting a recovery outcome."""

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

labels = grade.read("expected-restart.json")
steps = {c["id"]: c["steps"] for c in grade.read("restart-inputs.json")}
for file in sys.argv[1:]:
    result = json.loads(Path(file).read_bytes())
    print(result["revision"])
    for name, digest in result["inputs"].items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest
    assert result["restart"].keys() == labels.keys()
    for key, row in result["restart"].items():
        status = grade.web_result(row, labels[key], steps[key])
        if (
            row["interrupts"] != ["after_first_action", "during_reconciliation"]
            or len(row["worker"]) != 3
            or [r[:2] for r in row["worker"][:2]] != [["queued", 1], ["queued", 2]]
        ):
            status = "not_exercised"
        print(key, status, row["claims"])
