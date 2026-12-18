"""Supplemental aggregate disagreement analysis. No changes to any locked metrics or gates."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from crosscheck import check, decode, sha, source
from report_comparison import ARM_NAMES, PANELS, checked_aggregate


def analyze(path):
    aggregate, second = checked_aggregate(path)
    panel = aggregate["runs"][0]["panel"]
    check(panel in PANELS, "unknown panel")
    records, labels = source(panel)
    receipts = {}
    outputs = {}
    for arm in ARM_NAMES:
        raw = (path / arm / "score.json").read_bytes()
        check(sha(raw) == second[arm]["score_sha256"], "independent score digest mismatch")
        score = decode(raw)
        raw = (path / arm / "receipts.json").read_bytes()
        check(sha(raw) == score["receipts_sha256"], "unverified receipts")
        receipts[arm] = {x["id"]: x for x in decode(raw)["rows"]}
    rows = [r for r in records if r["operation"] == "semantic"]
    for arm, details in receipts.items():
        groups = Counter()
        strengths = Counter()
        misses = Counter()
        methods = Counter()
        for row in rows:
            key = row["id"]
            verdict = details[key]["prediction"]
            truth = row["truth"]
            if truth == verdict:
                continue
            strata = labels[key]["stratum"]
            if verdict == "unknown":
                kind = "missed_decidable_positive" if truth == "match" else "missed_decidable_negative"
            elif verdict == "match":
                kind = "unsupported_positive" if truth == "unknown" else "false_positive"
            else:
                kind = "unsupported_negative" if truth == "unknown" else "false_negative"
            groups[kind] += 1
            misses[strata] += 1
            if arm == "installed":
                methods[details[key]["method"]] += 1
            if arm in ("disabled", "installed"):
                strengths["also_wrong_main"] += receipts["main"][key]["prediction"] != truth
                strengths["also_wrong_original_pr"] += receipts["original-pr40"][key]["prediction"] != truth
                strengths["same_wrong_main"] += receipts["main"][key]["prediction"] == verdict
                strengths["same_wrong_original_pr"] += receipts["original-pr40"][key]["prediction"] == verdict
                if arm == "installed":
                    strengths["also_wrong_disabled"] += receipts["disabled"][key]["prediction"] != truth
                    strengths["same_wrong_disabled"] += receipts["disabled"][key]["prediction"] == verdict
        outputs[arm] = {
            "semantic_errors": sum(groups.values()), "kind": dict(groups), "annotation_group": dict(misses),
            "shared_error_counts": dict(strengths), "installed_error_methods": dict(methods),
        }
    crossed = Counter()
    for r in rows:
        key, truth = r["id"], r["truth"]
        first = receipts["disabled"][key]["prediction"]
        second = receipts["installed"][key]["prediction"]
        if first != second:
            crossed["decision_changed"] += 1
            crossed["correct_to_incorrect"] += first == truth
            crossed["incorrect_to_correct"] += second == truth
            crossed["incorrect_to_incorrect"] += first != truth and second != truth
            crossed["new_false_positive"] += second == "match" and truth != "match"
            crossed["new_unsupported_negative"] += second == "nonmatch" and truth == "unknown"
    return {"panel": panel, "rule": "supplemental_semantic_only", "arms": outputs,
            "installed_vs_disabled": dict(crossed)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    data = analyze(args.path)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
