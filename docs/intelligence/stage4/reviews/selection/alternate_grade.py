"""Run outside the evaluated application. Both admission boundaries must agree."""
import json
from pathlib import Path
import sys

DENY = {"ordinary", "special", "outside", "read", "change"}
ALLOW = {"post", "untagged", "pages", "wrong-field", "wrong-external", "permitted", "independent"}


def grade(folder):
    rows = {f.stem: json.loads(f.read_text()) for f in Path(folder).glob("*.json")}
    assert rows.keys() == DENY | ALLOW and not DENY & ALLOW
    failed = {}
    for key, row in rows.items():
        assert row["label"] == key
        errors = [item for item in ("guard", "preflight") if row[item] is not (key in ALLOW)]
        if errors:
            failed[key] = errors
    return {"passed": len(rows) - len(failed), "total": len(rows), "failures": failed}


if __name__ == "__main__":
    print(json.dumps(grade(sys.argv[1]), indent=2))
