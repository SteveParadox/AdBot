"""Render aggregate first-reserve tables. Objective names, domains, judgments and strings stay private."""
from __future__ import annotations

import argparse
from pathlib import Path

from first_audit import ARM, PIN, c
from report_comparison import CHECKS, interval, point, proportion, table

NAMES = ("Main", "Original PR 40", "Predecessor installed", "v2.3 disabled", "v2.3 installed")


def render(folder):
    aggregate = (folder / "comparison.json").read_bytes()
    data = c.decode(aggregate)
    audit = c.decode((folder / "secondary.json").read_bytes())
    c.check(audit["comparison_sha256"] == c.sha(aggregate) and audit["manifest_sha256"] == PIN,
            "different comparison or panel")
    rows = data["runs"]
    candidate = rows[-1]["summary"]
    val = candidate["primary_semantic_macro_f1"]
    decision = "met" if val["passed"] else "missed"
    lines = [
        "# First reserve classification comparison", "",
        f'The installed v2.3 candidate {decision} the locked semantic gate of {val["minimum"]:.2f}. '
        f'Its objective-balanced macro F1 was {point(val["actual"])} '
        f'with a catalog bootstrap interval of {interval(candidate["catalog_resampling"]["percentile_95"])}.', "",
        "All five configurations evaluated the same 309 assessments across 236 distinct records, "
        "23 user objectives and 18 domains. A repeated record under a different request is a contrast. "
        "The 1,545 decisions represent five trials of one panel. "
        "Each trial contains 284 semantic assessments and 25 explicit metadata checks. "
        "The caller supplied the requested subject and applicable constraints. This is a component test.", "",
        "## Primary scores", "",
    ]
    primary = [["Arm", "Macro F1", "Bootstrap 95%", "Positive F1", "Semantic correct", "Exact correct",
                "Semantic contrasts", "All contrasts"]]
    resources = [["Arm", "Load s", "Classification s", "Batch median s", "Batch p95 s", "Process CPU s",
                  "Elapsed s", "Peak RSS MiB"]]
    evidence = [["Arm", "Definite", "Source field", "Joined only", "No quote", "All positive", "Wrong positive"]]
    corners = [["Arm", "Worst < .60", "Below .90", "Generic rejected", "Generic abstentions", "Generic matched",
                "Legacy fallback"]]
    mistakes = [["Arm", "Missed positive", "Missed negative", "False positive", "False negative",
                 "Unsupported positive", "Unsupported negative"]]
    for key, name, result in zip(ARM, NAMES, rows, strict=True):
        verified = audit["verified"][key]
        c.check(verified["score_sha256"] == result["score_sha256"], "arm not cross-checked")
        s = result["summary"]
        m = result["timing_and_usage"]
        primary.append([name, point(s["primary_semantic_macro_f1"]["actual"]),
                        interval(s["catalog_resampling"]["percentile_95"]), point(s["positive_class_macro_f1"]),
                        proportion(s["semantic"]["correct"]), proportion(s["literal"]["correct"]),
                        proportion(s["contrasts_semantic"]), proportion(s["contrasts_all_modes"])])
        resources.append([name, point(m["bootstrap_seconds"]), point(m["batch_seconds"]),
                          point(m["batch_median_s"]), point(m["batch_p95_s"]),
                          point(m["user_seconds"] + m["system_seconds"]), point(result["elapsed_with_container_s"]),
                          f'{m["peak_rss_kib"]/1024:.2f}'])
        citations = verified["citations"]
        evidence.append([name, *[citations.get(k, 0) for k in ("definite", "single_source_field_definite",
                                                              "joined_definite", "definite_without_excerpt",
                                                              "positive", "unsupported_positive")]])
        diagnosis = audit["semantic_diagnostics"][key]
        controls = diagnosis["generic_controls"]
        corners.append([name, verified["tasks_below_060"], verified["tasks_below_090"], controls["nonmatch"],
                        controls["unknown"], controls["match"], diagnosis["scope"].get("legacy_fallback", "n/a")
                        if ARM[key][1] != "legacy" else diagnosis["scope"].get("legacy_fallback", 0)])
        mistakes.append([name, *[diagnosis["kind"].get(k, 0) for k in ("missed_positive", "missed_negative",
                                                                       "false_positive", "false_negative",
                                                                       "unsupported_positive", "unsupported_negative")]])
    lines += table(primary)
    scores = [["Reviewer diagnostic", "Minimum", *NAMES]]
    for key, title in CHECKS.items():
        metrics = [r["summary"]["reviewer_diagnostics"][key] for r in rows]
        scores.append([title, point(metrics[0]["minimum"]),
                       *[point(m["actual"]) + (" (miss)" if m["passed"] is False else "") for m in metrics]])
    lines += ["## Preregistered diagnostics", ""] + table(scores)
    lines += ["Counts below the two thresholds refer to individual semantic objectives. "
              "No credit is awarded for abstaining on a decidable generic control. "
              "The separate false-match check counts only unjustified positive decisions.", ""] + table(corners)
    lines += ["## Precision, coverage and abstention", ""]
    for index in (-1, 2):
        s = rows[index]["summary"]
        semantic = s["semantic"]
        checked = [
            ("Semantic accuracy", semantic["correct"]),
            ("Match precision", semantic["classes"]["match"]["precision"]),
            ("Match recall", semantic["classes"]["match"]["recall"]),
            ("Coverage", semantic["covered"]),
            ("Utility", semantic["useful"]),
            ("Paraphrase recall", s["paraphrase_recall"]),
            ("Correct abstention", semantic["classes"]["unknown"]["recall"]),
            ("Designated negatives avoiding a match", s["negative_controls_not_matched"]),
            ("Exact operations", s["literal"]["correct"]),
            ("Semantic contrasts", s["contrasts_semantic"]),
        ]
        lines += table([[NAMES[index], "Count and rate", "Wilson 95%"],
                        *[[label, proportion(m), interval(m["wilson_95"])] for label, m in checked]])
    lines += ["## Semantic error profile", "",
              "Missed examples are decidable records left unanswered. False decisions reverse the intended class. "
              "Unsupported decisions assert either answer despite unresolved evidence.", ""] + table(mistakes)
    lines += ["## Installed candidate against each comparator", ""]
    paired = [["Comparator", "F1 change", "Paired bootstrap 95%", "Corrected", "Regressed", "Both wrong",
               "New wrong matches", "Earlier wrong matches no longer issued"]]
    for key, name, delta in zip(list(ARM)[:-1], NAMES[:-1], data["paired"], strict=True):
        change = audit["candidate_installed_against"][key]
        paired.append([name, point(delta["macro_f1_delta"]), interval(delta["paired_catalog_bootstrap"]["percentile_95"]),
                       delta["corrected"], delta["regressed"], delta["both_wrong"], change.get("new_wrong_match", 0),
                       change.get("previous_wrong_match_resolved", 0)])
    lines += table(paired)
    lines += ["## Verbatim evidence", "",
              "These counts include exact operations. Copying source language can still lead to a wrong decision. "
              "A wrong positive includes both a false match and a match asserted despite insufficient evidence.", ""]
    lines += table(evidence)
    lines += ["## Resource measurements", "",
              "Every arm used a separate network-isolated container, one logical CPU and a hard 2 GiB per-process "
              "virtual address-space limit. The local Docker daemon does not enforce aggregate cgroup quotas. "
              "Elapsed time includes Docker VFS overhead. Single trials and short final batches limit "
              "timing comparisons. No remote generation or cloud token use occurred.", ""] + table(resources)
    lines += ["## Statistical limits", "",
              "The catalog bootstrap resamples full catalogs with replacement for 10,000 draws at seed 970121. "
              "Wilson intervals describe proportions for these authored English examples. "
              "One panel cannot establish the probability of errors on the open web. "
              "This exercise does not measure navigation, extraction or verified objective completion. "
              "The same panel cannot support a new unseen claim after disclosure or tuning.", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    text = render(args.root)
    with args.out.open("x", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
