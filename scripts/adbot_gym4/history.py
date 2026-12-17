"""Trace matched probe results and changed source groups without importing application code."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from . import audit, frozen, metrics, runner, sandbox

# Group Git identities, not inferences about which path the application actually exercised.
GROUPS = {
    "planning": ("agent/planning.py", "agent/routing.py", "agent/adaptation.py", "cognition/strategy.py"),
    "provider": (
        "agent/model.py",
        "agent/model_contract.py",
        "agent/provider_routing.py",
        "agent/capability_registry.py",
        "provider_quota.py",
    ),
    "prompt_context": ("agent/model_context.py", "agent/prompts", "research/prompts"),
    "budgets": ("agent/budgeting.py", "config.py"),
    "memory": ("cognition/memory/", "agent/memory.py", "research/memory.py"),
    "skills": ("cognition/skills/",),
    "collaboration": ("agent/claim_review.py", "cognition/collaboration"),
    "evidence": ("research/", "agent/research.py", "agent/outcomes.py"),
    "browser": ("agent/runner.py", "agent/controller.py", "agent/semantic_observer.py", "agent/structure.py"),
    "membership": ("agent/membership.py", "agent/offline_", "agent/classification.py", "agent/directory.py"),
}


def fingerprints(revision):
    files = {}
    for record in sandbox.git("ls-tree", "-r", "-z", revision, "--", "backend/app").split(b"\0"):
        if record:
            header, file = record.decode().split("\t", 1)
            files[file.removeprefix("backend/app/")] = header.split()[-1]
    return {
        group: frozen.digest(frozen.canonical({k: v for k, v in files.items() if k.startswith(prefixes)}))
        for group, prefixes in GROUPS.items()
    }


def trial(cases, current, baseline):
    check = audit.inspect(cases, current)
    if not check["semantic_measurement_usable"]:
        raise ValueError("Withhold comparisons with incomplete semantic measurements")
    before = {row["id"]: row for row in baseline["rows"] if row["mode"] == "primary"}
    after = {row["id"]: row for row in current["rows"] if row["mode"] == "primary"}
    pairs = metrics.paired(before, after)
    rates = current["metrics"]
    return {
        "exact": rates["primary"]["pass"],
        "latency": rates["primary"]["latency"],
        "domain_pass": {key: value["pass"] for key, value in rates["by_domain"].items()},
        "gained_ids": pairs["gained"],
        "lost_ids": pairs["lost"],
        "changed_responses": pairs["changed"],
        "methods": check["semantic_methods"],
        "semantic_macro_f1": rates["semantics"]["macro_f1"],
        "recovery": rates["recovery"]["pass"],
        "false_success": {
            name: counts["false_success_per_claim"] for name, counts in rates["decision_boundaries"].items()
        },
        "environment": current["environment"],
        "resource_monitor": current["supervisor"],
    }


def repeatability(trials):
    results = defaultdict(list)
    for item in trials:
        for row in item["rows"]:
            if row["mode"] == "primary":
                results[row["id"]].append(row["passed"])
    return {
        "trials": len(trials),
        "primary_attempts": sum(len(v) for v in results.values()),
        "all_trials_pass": metrics.proportion(sum(all(v) for v in results.values()), len(results)),
        "inconsistent_ids": sorted(k for k, v in results.items() if len(set(v)) > 1) if len(trials) > 1 else None,
    }


def history(paths, sealed=None):
    if not 2 <= len(paths) <= 32:
        raise ValueError("Provide two to 32 results on one split, baseline first")
    entries = []
    seen = set()
    for path in paths:
        report, receipt = runner.replay(path, sealed)
        if receipt in seen:
            raise ValueError("A duplicate receipt is not an independent measurement")
        seen.add(receipt)
        if not entries:
            baseline = report
            cases = frozen.load(report["split"], sealed if report["split"] == "heldout" else None)
        if report["split"] != baseline["split"] or len(report["trials"]) != len(baseline["trials"]):
            raise ValueError("History requires equal splits and trial counts")
        build = report["build"]
        groups = fingerprints(build["revision"])
        changed = [] if not entries else sorted(k for k, v in groups.items() if entries[0]["sources"][k] != v)
        entries.append(
            {
                "receipt": receipt,
                "started": report["started"],
                "revision": build["revision"],
                "tree": build["app_tree"],
                "library_digest": build["libraries"],
                "model_assets": build["asset"],
                "sources": groups,
                "source_groups_changed_from_baseline": changed,
                "repeatability": repeatability(report["trials"]),
                "trials": [
                    trial(cases, current, before)
                    for current, before in zip(report["trials"], baseline["trials"], strict=True)
                ],
            }
        )
    return {
        "manifest": frozen.MANIFEST,
        "split": baseline["split"],
        "baseline_receipt": entries[0]["receipt"],
        "summary_code": runner.code_digest(["history.py", "audit.py"]),
        "measurements": entries,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, nargs="+")
    parser.add_argument("--sealed", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = history(args.artifacts, args.sealed)
    print("History SHA-256", runner.save(args.out, result))


if __name__ == "__main__":
    main()
