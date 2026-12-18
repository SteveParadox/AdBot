"""Summarize raw diagnostic receipts with an independently supplied manifest."""
import csv
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v5_review_grade", HERE / "grade.py")
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)


def summarize(root):
    with grader.FILE.open() as handle:
        cases = list(csv.DictReader(handle, delimiter="\t"))
    scores = {}
    for mode in ("disabled", "native"):
        raw = json.loads((root / (mode + ".json")).read_text())
        grade = grader.grade(raw)
        by_group = {}
        for g in raw["groups"]:
            rows = [r for r in raw["items"] if cases[r["index"]]["group"] == g["group"]]
            by_group[g["group"]] = {
                "count": len(rows), "correct": sum(r["prediction"] == r["answer"] for r in rows),
                "wrong_inclusions": sum(r["prediction"] == "match" != r["answer"] for r in rows),
                "complete": g["complete"],
            }
        assert sum(g["count"] for g in by_group.values()) == grade["count"]
        evidence = json.loads((root / ("boundaries-" + mode + ".json")).read_text())
        assert len(evidence) == 12
        paths = {}
        for key in ("inline", "separate", "structured"):
            matches = [r for r in evidence if (r[key] if key == "structured" else r[key]["decision"]) == "match"]
            paths[key] = {
                "true_positives": sum(r["expected_match"] for r in matches),
                "false_positives": [r["case"] for r in matches if not r["expected_match"]],
                "false_negatives": [r["case"] for r in evidence if r["expected_match"] and r not in matches],
            }
            if key != "structured":
                paths[key]["wrong_receipts"] = sum(
                    not r["expected_match"] and r[key]["publishable_with_plan_met"] for r in evidence
                )
        scores[mode] = {
            **grade, "groups": by_group, "withdrawal_controls": paths, "elapsed_s": raw["runtime_s"],
            "peak_rss_linux_kib": raw["peak_rss_linux_kib"],
        }
    runtime = json.loads((root / "accounting.json").read_text())
    scores["assets"] = runtime["installation"]["bytes"]
    scores["resource_checks"] = {
        "confirmed_over_limit": [row["suffix"] for row in runtime["bytes"]
                                 if row["complete"] and row["records_json_utf8"] > row["limit_bytes"]],
        "resumed_receipt_identical": runtime["local"]["ordinary"] == runtime["local"]["resumed_after_settlement"],
        "disabled_charges": [runtime[k]["classification_calls"] for k in ("provider_disabled", "both_disabled")],
    }
    scores["data_sha256"] = sha256(grader.FILE.read_bytes()).hexdigest()
    return scores


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
