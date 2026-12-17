"""Rescore a complete AdBotGym v1 report before review. Never imports either app."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re

from .adbot_gym.__main__ import SPLITS, SUITE, dataset, manifest, summary, unique_keys, worker_summary
from .adbot_gym.grade import grade, paired, require, summarize


def match(stored, derived):
    # Distinguish False from 0 and reject NaN even if the same key occurs on both sides.
    require(json.dumps(stored, sort_keys=True, allow_nan=False) == json.dumps(derived, sort_keys=True, allow_nan=False))


def rescore(trials, cases):
    rows = []
    for stored, case in zip(trials["cases"], cases, strict=True):
        reply = ({"error": stored["error"], "elapsed_us": 0} if "error" in stored else
                 {"actual": stored["actual"], "elapsed_us": stored["elapsed_us"]})
        rows.append(grade(case, reply))
    match(trials["cases"], rows)
    match(trials["metrics"], summarize(rows))


def reconcile(integration):
    """Reconcile pytest verdicts and counter arithmetic. Browser assertions need replay."""
    rows = integration["cases"]
    for tests in SUITE.values():
        for key, count in tests.items():
            require(sum(row["id"].split("[", 1)[0] == "test_" + key for row in rows) == count)
    require(len(rows) == sum(sum(tests.values()) for tests in SUITE.values()))
    require(all(row["passed"] is (row["failure"] is None) for row in rows))
    worker = integration["simulated_worker"]
    match(worker, worker_summary(rows, worker["flows"]))


def verify(report):
    require(report["version"] == 1 and report["harness"] == manifest())
    require(report["dataset_sha256"] == report["harness"]["v1.json"])
    require(all(re.fullmatch(r"[0-9a-f]{40}", report[key]) for key in ("base", "candidate")))
    require(set(report["deterministic"]) == set(SPLITS))
    require(report["loopback"]["configuration"]["fixtures"] == report["base"])
    require(report["loopback"]["base"]["chromium"] == report["loopback"]["candidate"]["chromium"])
    cases = dataset()
    for split, group in [*report["deterministic"].items(), ("loopback", report["loopback"])]:
        for side in ("base", "candidate"):
            if split == "loopback":
                reconcile(group[side])
            else:
                require(group[side]["split"] == split)
                rescore(group[side], [case for case in cases if case["split"] == split])
        match(group["comparison"], paired(group["base"]["cases"], group["candidate"]["cases"]))
    derived = dict(report)
    summary(derived)
    match(report, derived)
    return report["passed_selected_checks"]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        require(args.receipt.stat().st_size <= 16_000_000)
        report = json.loads(args.receipt.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        passed = verify(report)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, ArithmeticError, IndexError, RecursionError):
        parser.error("Incomplete or inconsistent receipt, or harness mismatch. Replay the pinned comparison.")
    print(json.dumps({"base": report["base"], "candidate": report["candidate"], "passed_selected_checks": passed}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
