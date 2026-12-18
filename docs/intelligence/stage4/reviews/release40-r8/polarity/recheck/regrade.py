"""Combine already recorded public rechecks without invoking any application code."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def read(root, name):
    return json.loads((root / f"{name}.json").read_text())


def count_withdrawals(root):
    modes = {}
    for mode in ("disabled", "native"):
        rows = read(root, "boundaries-" + mode)
        assert len(rows) == 12 and sum(r["expected_match"] for r in rows) == 3
        scores = {"structured": sum((r["structured"] == "match") == r["expected_match"] for r in rows)}
        for key in ("inline", "separate"):
            scores[key] = sum((r[key]["decision"] == "match") == r["expected_match"]
                              == r[key]["publishable_with_plan_met"] for r in rows)
        modes[mode] = scores
    return modes


def count_references(root, name):
    raw = read(root, name)
    data = (HERE / "referents.tsv").read_bytes()
    assert raw["pin"] == sha256(data).hexdigest()
    labels = {r["answer"]: bool(int(r["permit"])) for r in csv.DictReader(data.decode().splitlines(), delimiter="\t")}
    by_answer = {r["answer"]: r for r in raw["controls"]}
    assert by_answer.keys() == labels.keys() and len(labels) == len(raw["controls"]) == 6
    return {"revision": raw["revision"], "n": len(labels),
            "wrong_positive_receipts": [k for k in labels if not labels[k] and by_answer[k]["directory_match"]
                                        and by_answer[k]["publication"]],
            "wrong_structured_approvals": [k for k in labels if not labels[k] and by_answer[k]["structured"] == "match"],
            "correct_joint": sum(labels[k] == by_answer[k]["directory_match"] == by_answer[k]["publication"]
                                 == (by_answer[k]["structured"] == "match") for k in labels)}


def summarize(root):
    candidate = read(root, "directory")["revision"]
    assert read(root, "structured")["revision"] == read(root, "roles")["revision"] == candidate
    assert read(root, "changes")["candidate"] == candidate == read(root, "referents-r10")["revision"]
    result = {"revision": candidate, "withdrawals_of_12": count_withdrawals(root)}
    result["restoration_of_3"] = {name: sum(all(row["checks"].values()) for row in read(root, name)["cases"])
                                  for name in ("upgrade", "reobserve")}
    result["answers"] = {key: count_references(root, "referents-" + key) for key in ("r9", "r10")}
    return result


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
