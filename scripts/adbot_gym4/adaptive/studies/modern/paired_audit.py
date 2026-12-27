"""Exploratory fixed-prediction audit, after primary scoring. No new forecasts."""

from __future__ import annotations
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import METHODS, SPLITS, attributed, panel_path, digest  # noqa: E402
from seal import check  # noqa: E402
from score import assess, by_class, distinct_order, paired, ratio  # noqa: E402


def pairs(rows, keys, relation):
    groups = defaultdict(list)
    for row in rows:
        key = keys[row["id"]][relation]
        if key:
            groups[key].append(row)
    results = Counter()
    for left, right in groups.values():
        if left["group"] != right["group"] or (left["gold"] == right["gold"]) != (
            relation == "paraphrase"
        ):
            raise ValueError("Invalid paired ground truth")
        if "error" in (left["label"], right["label"]):
            results["error"] += 1
        elif left["label"] == right["label"]:
            results["same_label"] += 1
        else:
            results["different_label"] += 1
        results["both_abstained"] += left["label"] == right["label"] == "unknown"
        results["both_correct"] += left["ok"] and right["ok"]
        results["both_evidenced"] += left["supported"] and right["supported"]
    if not groups:
        return None
    return {
        k: ratio(results[k], len(groups))
        for k in (
            "same_label",
            "different_label",
            "error",
            "both_abstained",
            "both_correct",
            "both_evidenced",
        )
    }


def inspect(cases, keys, records):
    by_method = {
        m: [
            assess(case, keys[i], records[i]["results"][m]) for i, case in cases.items()
        ]
        for m in METHODS
    }
    eligible = {
        i for i, r in records.items() if r["results"]["scope"]["reason"] == "pair"
    }
    on_scope = {m: [r for r in by_method[m] if r["id"] in eligible] for m in METHODS}
    return {
        "matched_n": len(eligible),
        "raw_to_scope_on_matched": paired(on_scope["full"], on_scope["scope"]),
        "methods": {
            name: {
                "on_matched": by_class(on_scope[name]),
                "paraphrase": pairs(rows, keys, "paraphrase"),
                "counterfactual": pairs(rows, keys, "counterfactual"),
                "invalid_acceptances": Counter(
                    "wrong_class" if not r["ok"] else "reference_set"
                    for r in rows
                    if r["label"] == "match" and not r["supported"]
                ),
            }
            for name, rows in by_method.items()
        },
    }


def analyze(root, folder):
    frozen = check(folder)
    base = json.loads((folder / "scores.json").read_bytes())
    if base["seal"] != digest(folder / "sealed.json") or base["scorer"] != digest(
        HERE / "score.py"
    ):
        raise ValueError("Score mismatch")
    obj = {
        "status": "post_score_diagnostic",
        "script": digest(HERE / "paired_audit.py"),
        "scores": digest(folder / "scores.json"),
        "studies": {},
    }
    for split in SPLITS:
        path = panel_path(root, split)
        keyfile = path.with_name("keys.jsonl")
        if base["inputs"][split] != dict(inputs=digest(path), keys=digest(keyfile)):
            raise ValueError("Source mismatch")
        cases = distinct_order(path)
        keys = distinct_order(keyfile)
        insufficient = Counter()
        for i, c in cases.items():
            wanted = set(keys[i]["evidence"])
            attributable = {c["passages"][k]["id"] for k in attributed(c)}
            if not wanted.issubset(attributable):
                insufficient[keys[i]["label"]] += 1
        obj["studies"][split] = {
            "lost_references": insufficient,
            "graphs": {
                v: inspect(cases, keys, distinct_order(folder / v / (split + ".jsonl")))
                for v in frozen["runs"]
            },
        }
    return obj


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.root.resolve(), args.folder.resolve())
    with args.out.open("x") as stream:
        stream.write(
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        )
