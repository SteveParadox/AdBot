"""Independent first-reserve audit. Reads retained observations. Never launches the agent."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import crosscheck as c

PIN = "84898ad8164aadbc80298134be6fdd7abcf682b85f08b42db8aa4ef19c30d286"
CANDIDATE = "e0d4ba46899748af7e03f64b48e8b8b82b8e7f95"
IMAGE = "sha256:c92b6727b82477d1495461898dfd6d8ab45a3d1f076c9b1523abbe3e79752482"
ARM = {
    "main": ("ff02191853056399a96a5e8b033ed2bd6a4c2821", "legacy", "ab7203a8bccffd585c1fdfb50b77fca8cfaad29d"),
    "original-pr40": ("e11e8fc4a064bcb6bb59eb1e77e997b00daf2f95", "legacy", "24be53cd78c3ed3ee746c17af0da2117f12f3ed6"),
    "predecessor": ("e708812abf6cf1393eac58b0d316d991ead17bce", "installed", "92e4fcb86fbccf6a33bf46ae4cd4aa17f8cb4461"),
    "disabled": (CANDIDATE, "disabled", "7715fe01288803f1010b409de4657f2fb066e3bb"),
    "installed": (CANDIDATE, "installed", "7715fe01288803f1010b409de4657f2fb066e3bb"),
}
c.PINS["reserve"] = PIN


def scores(rows, notes, predictions):
    groups = defaultdict(list)
    for x in rows:
        if x["operation"] != "semantic":
            continue
        groups[x["objective"]].append({**x, "prediction": predictions[x["id"]]})
    result = {}
    for task, items in groups.items():
        pair = c.harmonic(items, "match") + c.harmonic(items, "nonmatch")
        catalog = notes[items[0]["id"]]["catalog"]
        result[(catalog, c.sha(task.encode())[:16])] = pair / 2
    return result


def check_interval(values, data):
    index = defaultdict(list)
    for (catalog, task), val in sorted(values.items()):
        index[catalog].append(float(val))
    reference = list(index.values())
    n = len(reference)
    c.check(data["n"] == n and data["seed"] == 970121 and data["draws"] == 10000, "sampling mismatch")
    rng = random.Random(970121)
    samples = []
    for _ in range(10000):
        selected = [reference[rng.randrange(n)] for _ in range(n)]
        samples.append(sum(sum(g) for g in selected) / sum(map(len, selected)))
    samples.sort()
    c.close(data["percentile_95"][0], samples[250])
    c.close(data["percentile_95"][1], samples[9749])


def detached(folder, expected):
    with TemporaryDirectory(dir=folder.parent) as tmp:
        target = Path(tmp) / "independent.json"
        subprocess.run(
            [sys.executable, "-B", c.ROOT / "grade.py", "score", "reserve", PIN,
             "--candidate", expected["revision"], "--predictions", folder / "answers.json", "--out", target],
            check=True, cwd=c.ROOT, capture_output=True,
        )
        raw = target.read_bytes()
        for key, value in c.decode(raw).items():
            c.check(expected["panel_sha256" if key == "manifest_sha256" else key] == value, "detached grade differs")
        return c.sha(raw)


def diagnose(rows, notes, outputs):
    kinds, groups, methods, generic, coverage = (Counter() for _ in range(5))
    mismatches = {
        ("match", "unknown"): "missed_positive",
        ("nonmatch", "unknown"): "missed_negative",
        ("nonmatch", "match"): "false_positive",
        ("match", "nonmatch"): "false_negative",
        ("unknown", "match"): "unsupported_positive",
        ("unknown", "nonmatch"): "unsupported_negative",
    }
    for x in rows:
        idx = x["id"]
        if x["operation"] != "semantic":
            continue
        annotation = notes[idx]["stratum"]
        observed = outputs[idx]
        decision = observed["prediction"]
        if observed["method"] == "legacy_fallback_entity":
            coverage["legacy_fallback"] += 1
        if x.get("target_type"):
            coverage["type_constrained"] += 1
        if annotation == "generic_control":
            generic[decision] += 1
        if decision == x["truth"]:
            continue
        kinds[mismatches[(x["truth"], decision)]] += 1
        groups[annotation] += 1
        methods[observed["method"]] += 1
    return {"errors": sum(kinds.values()), "kind": dict(kinds), "stratum": dict(groups), "method": dict(methods),
            "generic_controls": {k: generic[k] for k in sorted(c.LABELS)}, "scope": dict(coverage)}


def paired(rows, old, new, ref):
    counts = Counter()
    for row in rows:
        if row["operation"] != "semantic":
            continue
        x, y, truth = old[row["id"]], new[row["id"]], row["truth"]
        counts["corrected"] += y == truth and x != truth
        counts["regressed"] += y != truth and x == truth
        counts["both_correct"] += y == truth and x == truth
        counts["both_wrong"] += y != truth and x != truth
        if x == y:
            continue
        counts["changed"] += 1
        counts["new_wrong_match"] += y == "match" and truth != "match"
        counts["previous_wrong_match_resolved"] += x == "match" and truth != "match"
    for key in ("corrected", "regressed", "both_correct", "both_wrong"):
        c.check(counts[key] == ref[key], "paired correctness mismatch")
    return dict(counts)


def run(folder):
    c.locked(c.ROOT / "crosscheck.py", "1e788d5cbdf204ee1caea8fa5b93e70eedf18b7d1c0782d6670de2e13fb73aa1")
    c.locked(c.ROOT / "run_first_e0d4ba46.sh", "0c0b50cf0ef987c639273d2a3426a618c570b1e9b0810f6df8a2e876f3dc76ae")
    rows, notes = c.source("reserve")
    c.check((len(rows), len({x["name"] for x in rows}), len({x["domain"] for x in rows}),
             len({x["objective"] for x in rows})) == (309, 236, 18, 23), "sample changed")
    lines = (folder / "attempts.tsv").read_text().splitlines()[1:]
    expected = [["reserve", key, rev, mode, status] for key, (rev, mode, _) in ARM.items()
                for status in ("START", "COMPLETE")]
    c.check([line.split("\t")[1:] for line in lines] == expected, "trial ledger differs")
    aggregate = c.decode((folder / "comparison.json").read_bytes())
    values, decisions, checks, diagnostics = {}, {}, {}, {}
    for (key, (rev, mode, tree)), summary in zip(ARM.items(), aggregate["runs"], strict=True):
        sub = folder / key
        verified = c.verify("reserve", sub, rev)
        score = c.decode((sub / "score.json").read_bytes())
        c.check(verified["score_sha256"] == summary["score_sha256"], "wrong summary")
        c.check(summary["summary"] == score["summary"], "different scores")
        c.check(mode == score["mode"] and tree == score["app_tree"] and score["image"] == IMAGE, "runtime changed")
        c.check(type(score["stderr_bytes"]) is int and score["stderr_bytes"] >= 0, "invalid stderr size")
        c.check(score["limits"]["max_batch_size"] == 64 and score["limits"]["per_process_as_mib"] == 2048,
                "resource mismatch")
        c.check(mode != "installed" or score["asset"]["version"] == "membership-v1-596d35055680d64f",
                "asset mismatch")
        observed = c.decode((sub / "receipts.json").read_bytes())
        serialized = json.dumps({"metrics": observed["metrics"], "rows": observed["rows"]},
                                separators=(",", ":"), allow_nan=False).encode()
        verified["reconstructed_worker_output"] = c.sha(serialized) == score["stdout_sha256"]
        if not verified["reconstructed_worker_output"]:
            c.check(any(item.get("unmatched_excerpt") for item in observed["rows"]),
                    "unexpected worker-output mismatch")
        details = {p["id"]: p for p in observed["rows"]}
        response = {idx: p["prediction"] for idx, p in details.items()}
        decisions[key] = response
        values[key] = scores(rows, notes, response)
        check_interval(values[key], summary["summary"]["catalog_resampling"])
        verified["tasks_below_060"] = sum(x < Fraction(3, 5) for x in values[key].values())
        verified["detached_grade_sha256"] = detached(sub, score)
        verified["worker_stderr_bytes"] = score["stderr_bytes"]
        checks[key] = verified
        diagnostics[key] = diagnose(rows, notes, details)
    changes = {}
    for key, diff in zip(list(ARM)[:-1], aggregate["paired"], strict=True):
        delta = {k: value - values[key][k] for k, value in values["installed"].items()}
        c.close(sum(delta.values(), Fraction()) / len(delta), diff["macro_f1_delta"])
        check_interval(delta, diff["paired_catalog_bootstrap"])
        changes[key] = paired(rows, decisions[key], decisions["installed"], diff)
    return {"verified": checks, "semantic_diagnostics": diagnostics,
            "candidate_installed_against": changes,
            "manifest_sha256": PIN, "comparison_sha256": c.sha((folder / "comparison.json").read_bytes())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.root.resolve())
    with args.out.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps({"verified_arms": len(result["verified"]), "sha256": c.sha(args.out.read_bytes())}))


if __name__ == "__main__":
    main()
