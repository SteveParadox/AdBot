"""Recheck stored results and compute aggregate summaries without exposing private tasks or annotations."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

import controls
from compose import emit
from evaluate_limited import ASSETS, PANEL_PINS, sha
from grade import (attach, bootstrap, digest, file_bytes, grade, open_panel, parse, project, require)


def checked(run):
    score = parse(file_bytes(run / "score.json"))
    panel, pin = score["panel"], score["panel_sha256"]
    require(pin == PANEL_PINS[panel], "unexpected panel")
    rows, meta = controls.load(pin) if panel == "controls" else open_panel(panel, pin)
    projected = json.dumps(project(rows), ensure_ascii=False, separators=(",", ":")).encode()
    require(score["input_sha256"] == digest(projected), "input projection changed")
    require(score["exit_code"] == 0, "worker failed")
    require(score["limits"]["network"] == "none", "network policy mismatch")
    if score["mode"] == "installed":
        require(score["asset"]["hashes"] == ASSETS, "installed assets do not match")
    else:
        require("asset" not in score, "unexpected installed model")
    answers_raw, receipts_raw = file_bytes(run / "answers.json"), file_bytes(run / "receipts.json")
    require(digest(answers_raw) == score["predictions_sha256"], "answer digest mismatch")
    require(digest(receipts_raw) == score["receipts_sha256"], "receipt digest mismatch")
    answers, receipts = parse(answers_raw), parse(receipts_raw)
    require([{k: x[k] for k in ("id", "prediction")} for x in receipts["rows"]] == answers,
            "receipt and result mismatch")
    metrics = receipts["metrics"]
    require(metrics["model_provider"] == "disabled" and metrics["network"] == "loopback_only",
            "worker policy mismatch")
    require(sum(batch["n"] for batch in metrics["batches"]) == len(rows), "unexpected batch count")
    require(all(0 < batch["n"] <= score["limits"]["max_batch_size"] for batch in metrics["batches"]),
            "oversized batch")
    if score["limits"].get("enforcement") == "worker_affinity_and_hard_rlimits":
        limits = metrics["limits_observed"]
        require(len(limits["logical_cpu_affinity"]) == 1, "affinity mismatch")
        require(limits["hard_rlimits"] == {"virtual_bytes": 2048 << 20, "user_processes": 64,
                                           "cpu_seconds": 1190, "core_bytes": 0}, "limits changed")
        require(metrics["peak_rss_kib"] <= 2048 << 10, "peak memory too high")
        require(limits["peak_virtual_kib"] <= 2048 << 10, "peak address space too high")
    classified = attach(rows, meta, answers)
    for key, expected in grade(classified).items():
        require(score[key] == expected, "score component changed")
    if panel == "controls":
        negatives = [x for x in classified if x["stratum"] == "generic_control"]
        expected = {k: sum(x["prediction"] == k for x in negatives) for k in ("match", "nonmatch", "unknown")}
        require(score["designated_negative_predictions"] == expected, "negative control score changed")
    return score, receipts, classified


def report(run, score, receipts):
    summary = score["summary"]
    out = {k: score[k] for k in ("revision", "mode", "elapsed_with_container_s", "image", "panel", "limits",
                                 "input_sha256", "panel_sha256", "evaluation_harness_sha256", "worker_sha256")}
    out.update(
        score_sha256=sha(run / "score.json"),
        timing_and_usage=receipts["metrics"],
        number_quoting_source_verbatim=receipts["verbatim_evidence_count"],
        unmatched_excerpt_count=sum(bool(x.get("unmatched_excerpt")) for x in receipts["rows"]),
        summary=summary,
    )
    if score["panel"] == "development":
        out["method_counts"] = dict(Counter(r["method"] for r in receipts["rows"]))
    if score["panel"] == "controls":
        out["designated_negative_predictions"] = score["designated_negative_predictions"]
    return out


def paired(before, after):
    left, _, a = before
    right, _, b = after
    require(all(left[k] == right[k] for k in ("input_sha256", "panel", "panel_sha256", "limits", "image",
                                               "evaluation_harness_sha256", "worker_sha256")), "unpaired runs")
    require(set(left["by_task"]) == set(right["by_task"]), "different objectives")
    diff = []
    for key, t in left["by_task"].items():
        u = right["by_task"][key]
        require(t["catalog"] == u["catalog"], "unexpected catalog")
        diff.append({"catalog": t["catalog"], "balanced_f1": u["balanced_f1"] - t["balanced_f1"]})
    pairs = [(x["truth"] == x["prediction"], y["truth"] == y["prediction"])
             for x, y in zip(a, b, strict=True) if x["mode"] == "semantic"]
    return {
        "before": {"revision": left["revision"], "mode": left["mode"]},
        "after": {"revision": right["revision"], "mode": right["mode"]},
        "semantic_assessments": len(pairs),
        "corrected": pairs.count((False, True)),
        "regressed": pairs.count((True, False)),
        "both_correct": pairs.count((True, True)),
        "both_wrong": pairs.count((False, False)),
        "macro_f1_delta": mean(d["balanced_f1"] for d in diff),
        "paired_catalog_bootstrap": bootstrap(diff) if len({d["catalog"] for d in diff}) > 1 else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = [checked(path) for path in args.runs]
    aggregate = {
        "runs": [report(run, s, r) for run, (s, r, _) in zip(args.runs, results, strict=True)],
        "paired": [paired(before, results[-1]) for before in results[:-1]],
    }
    emit(args.out, aggregate)
    print(json.dumps({"runs_verified": len(results), "report_sha256": sha(args.out)}))


if __name__ == "__main__":
    main()
