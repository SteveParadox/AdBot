"""Check the independent review and yield only undisputed training listings."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = "7079bda377d77bbabec930994c6a96b0a8ff73e74f77126719f171d8492ed5da"
REVIEW = "3447d4e4bf3801cf0c8f5f66f8069f8c8f3e050ccfa195162f6efb57c4530e44"


def additions():
    raw = (HERE.parent / "relations-training2/training.jsonl").read_bytes()
    labels = (HERE / "annotations/review-1920.json").read_bytes()
    assert sha256(raw).hexdigest() == CORPUS and sha256(labels).hexdigest() == REVIEW
    rows = [json.loads(line) for line in raw.splitlines()]
    review = json.loads(labels)
    assert len(rows) == len(review) == 1920 and set(review) == {row["id"] for row in rows}
    disputed = {row["description"] for row in rows if row["truth"] != review[row["id"]]}
    assert len(disputed) == 6
    accepted = [row for row in rows if row["description"] not in disputed]
    assert len(accepted) == 1902
    for row in accepted:
        yield "additional", row, row
