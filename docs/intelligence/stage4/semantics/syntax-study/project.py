"""Regenerate answer-free NLP inputs in the same deterministic order."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE / "calibration-v4"))

from transfer import DIAGNOSTIC, NEWDEV, cases  # noqa: E402

PROJECT = ("id", "name", "description", "subject")
PANELS = (
    "released-v1/development",
    "released-v1/blind",
    "released-reserve1/reserve",
    "released-newdev/original/development",
)


def project(records, destination):
    with destination.open("x") as stream:
        for row in records:
            if row["operation"] == "semantic":
                print(json.dumps({k: row[k] for k in PROJECT if k in row}), file=stream)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    project(
        (
            record
            for file in PANELS
            for record in json.loads((BASE / (file + ".json")).read_text())
        ),
        out / "syntax.jsonl",
    )
    project(
        (row for panel in DIAGNOSTIC for row, _ in cases(panel, NEWDEV)),
        out / "extra-syntax.jsonl",
    )
