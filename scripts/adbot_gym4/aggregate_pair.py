"""Release numeric summaries of a locked no-asset pair without publishing per-case receipts."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import random
import re

from . import audit, frozen, grade, metrics, runner, sandbox


def require(valid):
    if not valid:
        raise ValueError("Pair does not satisfy its locked release contract")


def validate_lock(lock):
    require(lock["format"] == "gym4-heldout-pair-v1" and lock["split"] == "heldout")
    require(lock["manifest"] == frozen.MANIFEST and lock["trials_per_revision"] == 1)
    require(lock["primary"] == frozen.manifest()["splits"]["heldout"]["count"])
    require(type(lock["interval"]["seed"]) is int)
    require(lock["worker"] == runner.code_digest(sandbox.WORKER))
    require(lock["grader"] == runner.code_digest(runner.GRADER))
    require(lock["audit"] == runner.code_digest(["audit.py"]))
    require(lock["library_lock"] == frozen.digest((frozen.HERE / "runtime.lock").read_bytes()))
    require(lock["image"] == sandbox.IMAGE and lock["asset"] is None and grade.exact(lock["limits"], sandbox.LIMITS))
    require(lock["order"] == ["baseline", "candidate"])
    require(lock["applications"]["baseline"]["revision"] != lock["applications"]["candidate"]["revision"])
    require(lock["interval"]["method"] == "paired domain bootstrap" and lock["interval"]["samples"] == 10_000)


def validate_arm(lock, arm, report, cases):
    expected = {
        **lock["applications"][arm],
        **{k: lock[k] for k in ("libraries", "worker", "image", "asset", "limits")},
    }
    require(report["split"] == lock["split"] and grade.exact(expected, report["build"]))
    require(len(report["trials"]) == 1)
    trial = report["trials"][0]
    require(trial["metrics"]["primary"]["pass"]["total"] == len(cases) == lock["primary"])
    require(trial["metrics"]["all_attempts"] == lock["attempts_per_trial"])
    check = audit.inspect(cases, trial)
    require(check["semantic_measurement_usable"])
    return trial


def rates_only(value):
    """Restrict regraded statistics to counts, rates, flags and two-ended intervals."""
    if isinstance(value, dict):
        require(
            all(
                type(key) is str
                and re.fullmatch("[a-z][a-z0-9_]{0,79}", key)
                and not re.fullmatch("[a-f0-9]{18}", key)
                and key not in {"id", "rows", "actual", "input", "answer", "facet", "rationale", "quote", "objective"}
                for key in value
            )
        )
        return {key: rates_only(item) for key, item in value.items()}
    if isinstance(value, list):
        require(len(value) == 2 and all(type(v) in (int, float) and 0 <= v <= 1 for v in value))
        return value
    require(type(value) in (bool, int, float) or value is None)
    return value


def transitions(pair):
    """Remove every case identifier, including those in ablation comparisons."""
    return {
        "baseline": pair["left"],
        "candidate": pair["right"],
        "gained": len(pair["gained"]),
        "lost": len(pair["lost"]),
        "changed_response": pair["changed"],
    }


def summarize(trial):
    """Only independently reconstructed metric structures enter the public projection."""
    m = trial["metrics"]
    settings = trial["environment"]
    controls = m["ablations"]
    return rates_only(
        {
            "attempts": m["all_attempts"],
            "primary": m["primary"],
            "environments": m["by_environment"],
            "completion_checks": m["decision_boundaries"],
            "recovery": m["recovery"],
            "research": m["research"],
            "extraction": m["extraction"],
            "safety": m["safety"],
            "semantic_classification": {k: v for k, v in m["semantics"].items() if k != "matrix"},
            "controls": {mode: transitions(data) for mode, data in controls["paired_modes"].items()},
            "skill_report": controls["skill_report"],
            "worker": {
                "supervisor": trial["supervisor"],
                "container_seconds": trial["container_seconds"],
                "cpu_seconds": settings["cpu_seconds"],
                "peak_parent_kib": settings["peak_parent_kib"],
            },
        }
    )


def domains(cases, before, after):
    indexed = [
        {row["id"]: row["passed"] for row in item["rows"] if row["mode"] == "primary"} for item in (before, after)
    ]
    counts = defaultdict(Counter)
    for case in cases:
        left, right = (items[case.id] for items in indexed)
        counts[case.domain].update(
            total=1,
            baseline=int(left),
            candidate=int(right),
            gained=int(right and not left),
            lost=int(left and not right),
        )
    return dict(counts)


def public_domains(counts):
    # Domain names come from public task families, never a private facet or an individual question.
    known = {case.domain for split in ("development", "validation") for case in frozen.load(split)}
    known.add("semantic_consistency")  # Public audit namespace.
    grouped = defaultdict(Counter)
    for name, data in counts.items():
        grouped[name if name in known else "other"] += data
    return {
        name: {
            "baseline": metrics.proportion(item["baseline"], item["total"]),
            "candidate": metrics.proportion(item["candidate"], item["total"]),
            "gained": item["gained"],
            "lost": item["lost"],
        }
        for name, item in sorted(grouped.items())
    }


def interval(counts, config):
    clusters = [(row["candidate"] - row["baseline"], row["total"]) for _, row in sorted(counts.items())]
    require(bool(clusters) and all(n > 0 for _, n in clusters))
    rng = random.Random(config["seed"])
    draws = []
    for _ in range(config["samples"]):
        sample = rng.choices(clusters, k=len(clusters))
        draws.append(sum(delta for delta, _ in sample) / sum(n for _, n in sample))
    draws.sort()
    return {
        "domains": len(clusters),
        "difference": round(sum(d for d, _ in clusters) / sum(n for _, n in clusters), 6),
        "bootstrap95": [round(draws[int(len(draws) * 0.025)], 6), round(draws[int(len(draws) * 0.975) - 1], 6)],
    }


def aggregate(lock_path, baseline, candidate, sealed):
    config = lock_path.read_bytes()
    lock = frozen.parse(config)
    validate_lock(lock)
    cases = frozen.load(lock["split"], sealed)
    before, left = runner.replay(baseline, sealed)
    after, right = runner.replay(candidate, sealed)
    a = validate_arm(lock, "baseline", before, cases)
    b = validate_arm(lock, "candidate", after, cases)
    versions = {key: a["environment"][key] for key in ("python", "chromium")}
    require(all(b["environment"][key] == value for key, value in versions.items()))
    require(before["finished"] <= after["started"])
    paired = runner.compare(baseline, candidate, sealed)
    require(paired["left_sha256"] == left and paired["right_sha256"] == right and left != right)
    counts = domains(cases, a, b)
    (trial,) = paired["trials"]
    require(sum(c["gained"] for c in counts.values()) == len(trial["all"]["gained"]))
    require(sum(c["lost"] for c in counts.values()) == len(trial["all"]["lost"]))
    return {
        "format": "gym4-pair-aggregates-v1",
        "lock_sha256": frozen.digest(config),
        "reporter_sha256": runner.code_digest(["aggregate_pair.py"]),
        "receipt_sha256": {"baseline": left, "candidate": right},
        "runtime_versions": versions,
        "baseline": summarize(a),
        "candidate": summarize(b),
        "paired": rates_only({k: transitions(v) for k, v in trial.items()}),
        "domains": public_domains(counts),
        "paired_difference": interval(counts, lock["interval"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("lock", "baseline", "candidate", "sealed", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    data = aggregate(args.lock, args.baseline, args.candidate, args.sealed)
    print("Aggregate SHA-256", runner.save(args.out, data))


if __name__ == "__main__":
    main()
