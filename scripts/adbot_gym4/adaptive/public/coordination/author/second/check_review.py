"""Reproduce the agreement audit from the exact projection, key and blind record."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from blind import DIR, inputs, render

AUTHOR_KEY = "c9b2105d132289ea2c7a61a948ae80e7cb54c6129eb3e96b80b33ee87ab95ad5"
BLIND_SUMS = "cffbd890e75620558425927ba0de904da469a04288f769b57a67f255eaf4e07d"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(path, expected):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, "Input changed")
    return data


def validate(rows, records, keys):
    require(len(keys) == len(records) == len(rows), "Wrong record count")
    identifiers = {item["id"] for item in rows}
    require(len(identifiers) == len(rows), "Duplicate projection")
    for file in (records, keys):
        require(identifiers == {item["id"] for item in file}, "Unequal ID sets")
    groups = defaultdict(list)
    for row in keys:
        groups[row["pair"]].append(row)
    entities = {r["id"]: (r["entity"], r["objective"]) for r in rows}
    for pair in groups.values():
        require(len(pair) == 2, "Broken pair")
        left, right = pair
        require(entities[left["id"]] == entities[right["id"]], "Unequal pair subjects")
        require(left["domain"] == right["domain"], "Unexpected pair domain")
        expected = "invariant" if left["label"] == right["label"] else "directional"
        require(expected == left["change"] == right["change"], "Inconsistent paired outcome")
    return groups


def compare(projection, key_path):
    sums = verified(DIR / "blind.sha256", BLIND_SUMS).decode().splitlines()
    prior = {}
    for row in sums:
        expected, name = row.split()
        prior[name] = verified(DIR / name, expected)
    source = projection.read_bytes()
    rows = inputs(source)
    require(render(source, prior["judgments.txt"].decode()) == prior["blind.jsonl"], "Blind replay failed")
    key_data = verified(key_path, AUTHOR_KEY)
    key_list = list(map(json.loads, key_data.splitlines()))
    blind = list(map(json.loads, prior["blind.jsonl"].splitlines()))
    groups = validate(rows, blind, key_list)
    keys = {row["id"]: row for row in key_list}
    counts = defaultdict(Counter)
    flags = []
    pair_verdicts, pair_proofs = set(), set()
    for number, (row, reader) in enumerate(zip(rows, blind, strict=True), 1):
        require(row["id"] == reader["id"], "Mismatched answers")
        author = keys[row["id"]]
        a, b = author["evidence"], reader["decisive"] or reader["partial"]
        require(a == sorted(set(a)), "Unsorted or repeated reference")
        require(all(type(pos) is int and 0 <= pos < len(row["passages"]) for pos in a), "Index out of range")
        require(bool(a) or author["label"] == "unknown", "Decisive outcome without references")
        same_label = author["label"] == reader["label"]
        same_evidence = a == b
        if not same_label:
            pair_verdicts.add(author["pair"])
        if not same_evidence:
            pair_proofs.add(author["pair"])
        for group in ("overall", author["label"]):
            counts[group].update(
                n=1,
                verdict_equal=int(same_label),
                evidence_equal=int(same_evidence),
                both_equal=int(same_label and same_evidence),
                first_contains_second=int(set(a).issuperset(b)),
            )
        if reader["review"] or not (same_label and same_evidence):
            flags.append(
                dict(
                    row=number,
                    id=row["id"],
                    same_label=same_label,
                    same_evidence=same_evidence,
                    first=a,
                    blind=b,
                    blind_review=reader["review"],
                )
            )
    rulings = json.loads((DIR / "review.json").read_bytes())
    require([r["row"] for r in rulings] == [f["row"] for f in flags], "Incomplete rulings")
    reconciliation = [{**flag, **judgment} for flag, judgment in zip(flags, rulings, strict=True)]
    summary = {
        "inputs": {
            "projected": sha256(source).hexdigest(),
            "key": AUTHOR_KEY,
            "blind": sha256(prior["blind.jsonl"]).hexdigest(),
            "pre_key_commitment": BLIND_SUMS,
        },
        "cases": dict(counts),
        "domains": len({item["domain"] for item in key_list}),
        "pairs": {
            "n": len(groups),
            "verdict_equal": len(groups) - len(pair_verdicts),
            "evidence_equal": len(groups) - len(pair_proofs),
            "both_equal": len(groups) - len(pair_verdicts | pair_proofs),
        },
        "reconciled_records": len(reconciliation),
        "exclusions": [r["id"] for r in reconciliation if not r["keep"]],
        "changed_labels": [],
        "changed_references": [],
    }
    return summary, reconciliation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("projected", type=Path)
    parser.add_argument("keys", type=Path)
    parser.add_argument("--out", type=Path, help="Optional output directory for verification")
    args = parser.parse_args()
    aggregate, report = compare(args.projected, args.keys)
    print(json.dumps(aggregate, sort_keys=True, indent=2))
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
        for key, data in [("agreement", aggregate), ("reconciliation", report)]:
            dest = args.out / (key + ".json")
            content = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
            if dest.exists():
                require(dest.read_bytes() == content, "Previous report does not match")
            else:
                with dest.open("xb") as output:
                    output.write(content)
