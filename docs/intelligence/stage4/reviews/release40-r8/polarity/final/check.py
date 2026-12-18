"""Regrade the final archived checks and contrast the scope of identical answers."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "recheck"))
from regrade import count_references, count_withdrawals, read  # noqa: E402


def cross(root, name):
    rows = read(root, name)["controls"]
    assert len(rows) == 12
    assert all(row["publication"] == row["directory_match"] == (row["structured"] == "match") for row in rows)
    return {"positive_heading_accepted_of_9": sum(r["publication"] for r in rows if r["positive_heading"]),
            "restrictive_heading_accepted_of_3": sum(r["publication"] for r in rows if not r["positive_heading"]),
            "affirmations_withheld": sorted({r["answer"] for r in rows
                                             if not r["publication"] and r["positive_heading"]})}


def summarize(root):
    reference = count_references(root, "referents")
    revision = reference["revision"]
    assert all(read(root, name)["revision"] == revision for name in (
        "directory", "structured", "roles", "confirmation-after"))
    assert read(root, "changes")["baseline"] == read(root, "confirmation-before")["revision"]
    assert read(root, "changes")["candidate"] == revision
    replay = {}
    for name in ("upgrade", "reobserve"):
        raw = read(root, name)
        assert {row["id"] for row in raw["cases"]} == {"03", "11", "12"}
        replay[name] = sum(all(row["checks"].values()) for row in raw["cases"])
    return {"heading_answers": reference, "withdrawals_of_12": count_withdrawals(root),
            "restoration_of_3": replay,
            "coverage_contrast": {v: cross(root, "confirmation-" + v) for v in ("before", "after")}}


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
