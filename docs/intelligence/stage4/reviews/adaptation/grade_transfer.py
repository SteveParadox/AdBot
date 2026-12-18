"""Apply the first review's attribution and completion criteria without modifying them."""

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

labels = grade.read("expected-transfer.json")
steps = {c["id"]: c["steps"] for c in grade.read("transfer-inputs.json")}
for file in sys.argv[1:]:
    result = json.loads(Path(file).read_bytes())
    print(result["revision"])
    for name, digest in result["inputs"].items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest
    assert result["transfer"].keys() == labels.keys()
    for key, row in result["transfer"].items():
        print(key, grade.web_result(row, labels[key], steps[key]), row["claims"])
