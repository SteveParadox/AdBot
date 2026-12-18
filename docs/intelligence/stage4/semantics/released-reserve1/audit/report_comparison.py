"""Render aggregate review tables without exposing objectives, domains, records or individual decisions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import crosscheck

ARM_NAMES = {
    "main": "Main",
    "original-pr40": "Original PR 40",
    "disabled": "Candidate, assets disabled",
    "installed": "Candidate, assets installed",
}
CHECKS = {
    "weakest_task": "Worst objective F1",
    "match_precision": "Precision of matches",
    "coverage": "Decidable coverage",
    "utility": "Decidable utility",
    "paraphrase_recall": "Paraphrase recall",
    "appropriate_abstention": "Appropriate abstention",
    "generic_negatives_not_matched": "Designated negatives avoiding match",
    "exact_operation_accuracy": "Exact-mode accuracy",
}
PANELS = {
    "development": "Development calibration",
    "controls": "Known-category companion",
    "blind": "Historical unseen catalog panel",
}


def point(n):
    return "n/a" if n is None else f"{n:.4f}"


def interval(bounds):
    return "n/a" if not bounds else f"{bounds[0]:.4f}–{bounds[1]:.4f}"


def proportion(data):
    if not data["n"]:
        return "n/a"
    return f'{data["successes"]}/{data["n"]} ({point(data["rate"])})'


def table(rows):
    return ["| " + " | ".join(map(str, row)) + " |" for row in (rows[0], ["---"] * len(rows[0]), *rows[1:])] + [""]


def checked_aggregate(path):
    result = json.loads((path / "comparison.json").read_text())
    independent = json.loads((path / "crosscheck.json").read_text())
    if len(result["runs"]) != len(ARM_NAMES) or set(independent) != set(ARM_NAMES):
        raise ValueError("comparison incomplete")
    for key, row in zip(ARM_NAMES, result["runs"], strict=True):
        check = independent[key]
        if any(row[x] != check[x] for x in ("revision", "mode", "panel", "score_sha256")):
            raise ValueError("independent grade references different candidate")
        if row["score_sha256"] != crosscheck.sha((path / key / "score.json").read_bytes()):
            raise ValueError("score changed")
    return result, independent


def describe(path):
    result, independent = checked_aggregate(path)
    arms = dict(zip(ARM_NAMES, result["runs"], strict=True))
    panel = arms["installed"]["panel"]
    summary = arms["installed"]["summary"]
    size = summary["semantic"]
    literal = summary["literal"]
    lines = [
        f"## {PANELS[panel]}", "",
        f'The panel has {size["assessments"]} semantic assessments across {size["tasks"]} objectives '
        f'and {summary["catalog_resampling"]["n"]} semantic catalogs. '
        f'There are {literal["assessments"]} additional assessments for explicit metadata operations. '
        "All four arms saw the same projected inputs in the same order.", "",
    ]
    if panel == "controls":
        lines += ["One catalog gives no meaningful interval across catalogs. This is a regression diagnostic. "
                  "It contributes nothing to the unseen score.", ""]
    elif panel == "development":
        lines += ["The implementation team could use this panel for calibration. These are development results.", ""]
    else:
        lines += ["This is the preregistered generalization gate. Evaluate the unrounded primary metric against 0.90. "
                  "Any subsequent tuning that uses these outcomes requires a fresh unseen evaluation.", ""]
    scores = [["Arm", "Macro F1", "95% interval", "Positive F1", "Semantic correct", "Exact correct",
               "Contrasts correct"]]
    usage = [["Arm", "Bootstrap s", "Classify s", "Median batch s", "p95 batch s", "CPU s",
              "Container s", "Peak RSS MiB"]]
    evidence = [["Arm", "Definite", "Verbatim source field", "Joined quote only", "Missing excerpt",
                 "Positive decisions", "Unsupported positives"]]
    for key, run in arms.items():
        label = ARM_NAMES[key]
        s = run["summary"]
        bounds = s["catalog_resampling"]["percentile_95"] if s["catalog_resampling"]["n"] > 1 else None
        scores.append([label, point(s["primary_semantic_macro_f1"]["actual"]), interval(bounds),
                       point(s["positive_class_macro_f1"]), proportion(s["semantic"]["correct"]),
                       proportion(s["literal"]["correct"]), proportion(s["contrasts_all_modes"])])
        m = run["timing_and_usage"]
        usage.append([label, point(m["bootstrap_seconds"]), point(m["batch_seconds"]), point(m["batch_median_s"]),
                      point(m["batch_p95_s"]), point(m["user_seconds"] + m["system_seconds"]),
                      point(run["elapsed_with_container_s"]), f'{m["peak_rss_kib"] / 1024:.2f}'])
        c = independent[key]["citations"]
        evidence.append([label, c["definite"], c.get("single_source_field_definite", 0), c.get("joined_definite", 0),
                         c.get("definite_without_excerpt", 0), c["positive"], c["unsupported_positive"]])
    lines += table(scores)
    diagnostics = [["Reviewer check", "Minimum", *ARM_NAMES.values()]]
    for key, name in CHECKS.items():
        values = [run["summary"]["reviewer_diagnostics"][key] for run in arms.values()]
        diagnostics.append([name, point(values[0]["minimum"]),
                            *[point(d["actual"]) + (" (miss)" if d["passed"] is False else "") for d in values]])
    lines += ["### Locked diagnostics", ""] + table(diagnostics)
    scope = [
        ("Precision of matches", size["classes"]["match"]["precision"]),
        ("Recall of matches", size["classes"]["match"]["recall"]),
        ("Decidable coverage", size["covered"]),
        ("Decidable utility", size["useful"]),
        ("Correct abstention", size["classes"]["unknown"]["recall"]),
        ("Paraphrase recall", summary["paraphrase_recall"]),
        ("Designated negatives avoiding match", summary["negative_controls_not_matched"]),
        ("Exact-mode accuracy", literal["correct"]),
    ]
    proportions = [["Installed candidate", "Count and rate", "Wilson 95% interval"]]
    for label, data in scope:
        proportions.append([label, proportion(data), interval(data["wilson_95"])])
    lines += table(proportions)
    if panel == "controls":
        extra = [["Arm", "Definite rejection", "Abstention", "False match"]]
        for k, r in arms.items():
            g = r["designated_negative_predictions"]
            extra.append([ARM_NAMES[k], g["nonmatch"], g["unknown"], g["match"]])
        lines += table(extra)
    lines += ["### Paired semantic differences", ""]
    paired = [["Installed compared with", "Corrected", "Regressed", "Both wrong", "Macro F1 change",
               "Paired 95% interval"]]
    for key, diff in zip(list(ARM_NAMES)[:-1], result["paired"], strict=True):
        b = diff["paired_catalog_bootstrap"]
        paired.append([ARM_NAMES[key], diff["corrected"], diff["regressed"], diff["both_wrong"],
                       point(diff["macro_f1_delta"]), interval(b["percentile_95"] if b else None)])
    lines += table(paired)
    lines += ["### Excerpt audit", "",
              "Counts include exact operations. An unsupported positive is an asserted match with a nonmatch "
              "or unknown reference. A copied excerpt can still support the wrong conclusion.", ""]
    lines += table(evidence)
    lines += ["### Resource observations", ""] + table(usage)
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    lines = [
        "# Independent offline classification comparison", "",
        "**Historical grades only. These panels have been retired. Any repeat is a non-blind regression.**", "",
        "These component measurements use one trial per arm and panel. Each trial evaluates the same catalog "
        "assessments. Counting the four arms as independent examples would inflate the sample size. "
        "See the locked protocol and reproduction instructions for conditions, limits and score definitions.",
        "",
        "Quoted proportions use Wilson intervals. The primary macro F1 and paired differences resample catalogs "
        "with replacement using the preregistered seed. A missing diagnostic is unverified. The weakest-task "
        "threshold and all other secondary diagnostics are scrutiny checks. A miss warrants investigation. "
        "The primary threshold applies to the unseen semantic panel. Neither passing a component threshold "
        "nor reproducing the frozen workflow establishes full autonomous capability.", "",
    ]
    for path in args.directories:
        lines.extend(describe(path))
    with args.out.open("x", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
