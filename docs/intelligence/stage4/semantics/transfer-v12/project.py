"""Read the sealed panels separately from the runtime. Pass only visible fields over stdin."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DIGEST = {
    "replica": "f96e9db4e7810e4c1a7adf5818a4cd9abe5d584135799915124dc573bc44654f",
    "holdout": "f18afa5c090d2ad2bbf43f93b79fd9323cb57aaac15f31c0306ada74b955a1b6",
    "challenge": "b69f4a578b5ee63bdb14c21d3b0160d945478f12cc2f01ffd1a8eb97a1ca2120",
}


def source(panel):
    data = (HERE / panel / "rows.json").read_bytes()
    if sha256(data).hexdigest() != DIGEST[panel]:
        raise ValueError("Panel has changed")
    return json.loads(data)


def observed(row):
    return {**{k: row[k] for k in ("id", "objective", "subject", "name", "description")},
            "label": row.get("category", row.get("label", "")), "operation": "semantic"}


if __name__ == "__main__":
    json.dump([observed(row) for row in source(sys.argv[1])], sys.stdout)
