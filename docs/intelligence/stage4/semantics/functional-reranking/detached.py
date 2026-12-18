"""Independently regrade every Newdev projection with its unmodified retired grader."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
GRADER = "797e0f26fc799f6184e8e71cd815c1ab3af1f00bb446185fe372e7f1b8737dee"
MANIFEST = "fea817affcd980cac180032744b5f8a8223f78d3322c19af92db710ccc17e2a1"


def load_grader():
    if not sys.flags.isolated or any(mod == "app" or mod.startswith("app.") for mod in sys.modules):
        raise ValueError("Use the isolated evaluator")
    path = HERE.parent / "released-newdev/original/grade.py"
    if sha256(path.read_bytes()).hexdigest() != GRADER:
        raise ValueError("Grader changed")
    spec = importlib.util.spec_from_file_location("grade", path)
    grader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grader)
    return grader


def run(results, out):
    grader = load_grader()
    data, labels = grader.open_panel("development", MANIFEST)
    raw = (results / "predictions.jsonl").read_bytes()
    records = [r for r in map(json.loads, raw.splitlines()) if r["panel"] == "newdev"]
    report = json.loads((results / "diagnostics.json").read_bytes())
    order = report["vote_order"]
    if len(order) != 60 or set(order) != report["comparisons"].keys() or any(len(r["votes"]) != 60 for r in records):
        raise ValueError("Expected all sixty comparisons")
    verification = {
        "grader_sha256": GRADER, "manifest_sha256": MANIFEST, "predictions_sha256": sha256(raw).hexdigest(),
        "rows": len(records), "results": {},
    }
    for i, key in enumerate(order):
        votes = [{"id": r["id"], "prediction": r["votes"][i]} for r in records]
        result = grader.grade(grader.attach(data, labels, votes))
        summary = result["summary"]
        ours = report["comparisons"][key]["scores"]["newdev"]
        if ({k: task["balanced_f1"] for k, task in result["by_task"].items()} != ours["by_objective"]
                or summary["primary_semantic_macro_f1"]["actual"] != ours["macro_f1"]
                or len(result["errors"]) != ours["assessments"] - ours["accuracy"]["correct"]):
            raise ValueError("Objective disagreement")
        diagnostics = summary["reviewer_diagnostics"]
        for theirs, metric in (
            ("weakest_task", "lowest_f1"), ("match_precision", "precision"), ("coverage", "coverage"),
            ("utility", "utility"), ("paraphrase_recall", "paraphrase_recall"),
            ("appropriate_abstention", "unknown_recall"),
        ):
            rate = ours[metric] if metric == "lowest_f1" else ours[metric]["rate"]
            if rate != diagnostics[theirs]["actual"]:
                raise ValueError(f"Diagnostic disagreement on {theirs}")
        if diagnostics["exact_operation_accuracy"]["actual"] != 1:
            raise ValueError("Literal check failed")
        neg = summary["negative_controls_not_matched"]
        if neg["n"] - neg["successes"] != ours["generic_controls_asserted"]:
            raise ValueError("Negative control disagreement")
        verification["results"][key] = {
            "macro": summary["primary_semantic_macro_f1"]["actual"],
            **{k: v["actual"] for k, v in diagnostics.items()}, "errors": len(result["errors"]),
            "errors_sha256": sha256(json.dumps(result["errors"], sort_keys=True).encode()).hexdigest(),
        }
    with out.open("x") as dest:
        dest.write(json.dumps(verification, indent=2, allow_nan=False) + "\n")
    print(f"Confirmed {len(order)} Newdev projections for {len(records)} records each")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.results, args.out)
