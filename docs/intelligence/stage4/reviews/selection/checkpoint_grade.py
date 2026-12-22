"""One interrupted observation. Preserve permitted discovery and suppress prohibited queries together."""
import json
from pathlib import Path
import sys

EXPECTED = {"label": "interrupted", "query_allowed": False, "pagination_allowed": True,
            "query_retained": False, "pagination_retained": True, "requests": 1, "restored_claim": True}


def grade(folder):
    path, = Path(folder).glob("*.json")
    row = json.loads(path.read_text())
    assert row.keys() == EXPECTED.keys()
    wrong = [name for name, value in EXPECTED.items()
             if row[name] != value or type(row[name]) is not type(value)]
    return {"passed": int(not wrong), "total": 1, "failures": {"interrupted": wrong} if wrong else {}}


if __name__ == "__main__":
    print(json.dumps(grade(sys.argv[1]), indent=2))
