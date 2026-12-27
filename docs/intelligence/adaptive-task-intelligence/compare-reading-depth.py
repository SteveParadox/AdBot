"""Compare three public, exactly aligned adaptive runs by task position.

The existing depth runner scores and verifies each run before this summary.
Use only after the depth checks in reproduction.md.
"""
import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

SPLITS = ("phase4", "routing_pairs", "coordination", "retell")
SEEDS = (104729, 457, 700419)


def load(directory, stem):
    return json.loads((directory / (stem + ".json")).read_bytes())


def compare(old, new):
    grades = []
    for folder in (old, new):
        report = load(folder, "report")
        adaptive = report["measurements"]["adaptive"]
        m = adaptive["metrics"]
        grades.append(dict(
            revision=load(folder, "frozen")["revision"],
            summary=sha256((folder / "report.json").read_bytes()).hexdigest(),
            cases=m["n"],
            correct=m["correct"],
            evidenced=m["correct_with_evidence"],
            unsupported=m["unsupported_acceptance"],
            wrong_abstention=m["wrong_abstention"],
            macro_f1=m["macro_f1"],
            calls=adaptive["calls"],
            attempts=adaptive["attempts"],
        ))
    trials = []
    for seed in SEEDS:
        a, b = (load(d, f"adaptive-{seed}") for d in (old, new))
        if a["source"] != b["source"] or a["order"] != b["order"]:
            raise ValueError("The inputs or ordering differ")
        changes = Counter()
        for x, y in zip(a["rows"], b["rows"], strict=True):
            u, v = x["actual"], y["actual"]
            if u != v:
                changes["any"] += 1
                for k in set(u) | set(v):
                    if u.get(k) != v.get(k):
                        changes[k] += 1
        trials.append(dict(seed=seed, changes=changes))
    return dict(versions=grades, comparisons=trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Path prefix ending in depth-H10")
    parser.add_argument("candidate", type=Path, help="Path prefix ending in depth-H11 or depth-H12")
    args = parser.parse_args()
    contrasts = {}
    for name in SPLITS:
        contrasts[name] = compare(Path(f"{args.reference}-{name}"), Path(f"{args.candidate}-{name}"))
    print(json.dumps(contrasts, indent=2, sort_keys=True))
