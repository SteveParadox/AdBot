"""Grade a complete run of the direct, public-only inference control after inference."""

import argparse
from collections import Counter
from pathlib import Path

from .trial import HERE, RULES, canonical, parse, load
from .grade import grade


def control_report(log, splits):
    lines = log.read_bytes().splitlines()
    meta = parse(lines[0])
    if meta["seed"] != RULES["seed"] or len(set(splits)) != len(splits):
        raise ValueError("Unregistered seed or duplicate splits")
    commitments = parse((HERE / "panels.json").read_bytes())
    received, usage = {}, Counter()
    for line in lines[1:]:
        row = parse(line)
        key = row["split"], row["id"]
        if key in received or key[0] not in splits:
            raise ValueError("Extra prediction")
        received[key] = row["result"]
        usage.update(row["result"].get("usage", {}))
    results, all_cases, all_keys, responses = {}, [], [], []
    for split in splits:
        if split not in commitments:
            raise ValueError("Unregistered public split")
        cases, keys = load(HERE / "public" / split, commitments[split])
        rows = [received.pop((split, c["id"])) for c in cases]
        results[split] = grade(cases, keys, rows)[0]
        all_cases.extend(cases)
        all_keys.extend(keys)
        responses.extend(rows)
    if received or len(set(c["id"] for c in all_cases)) != len(all_cases):
        raise ValueError("Unconsumed reply or split overlap")
    overall, _ = grade(all_cases, all_keys, responses)
    return dict(meta=meta, calls=len(responses), usage=usage, splits=results, overall=overall,
                binary_contradiction_measured=False,
                limitation="Direct label + citation control. No separate contradiction or role outputs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--splits", nargs="+", default=["phase2", "phase3", "phase4"])
    args = parser.parse_args()
    result = control_report(args.log, args.splits)
    with args.out.open("xb") as file:
        file.write(canonical(result) + b"\n")
    print(result["overall"]["correct"], result["overall"]["macro_f1"], result["usage"])
