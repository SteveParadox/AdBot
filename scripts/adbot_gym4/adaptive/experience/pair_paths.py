"""Audit application and browser comparisons for the public linked reading study."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from .linked_results import both
from .reading import BUDGET


def effects(group):
    pairs = []
    for offset in range(0, len(group), 2):
        a, b = group[offset:offset + 2]
        pairs.append(b - a)
    if len(pairs) != 16:
        raise ValueError("Expected sixteen schedule pairs")
    return dict(
        individual=pairs,
        by_variant=[dict(delta=mean(pairs[i::2]), **Counter(
            "gain" if y > 0 else "loss" if y < 0 else "tie" for y in pairs[i::2]
        )) for i in range(2)],
        together=both([a + b for a, b in zip(pairs[::2], pairs[1::2])]),
    )


def verify(document):
    meta, rows = document["header"], document["trials"]
    if (
        len(rows) != 32 or len(meta["order"]) != 32 or meta["interrupt"] is not None
        or type(meta["budget"]) is not int or meta["budget"] != BUDGET
    ):
        raise ValueError("Need a complete, uninterrupted experiment")
    for row, (n, b) in zip(rows, meta["order"], strict=True):
        if (
            type(n) is not int or type(b) is not bool
            or type(row["case"]) is not int or type(row["sampling"]) is not bool
        ):
            raise ValueError("Expected an integer position and a boolean treatment")
        if (row["case"], row["sampling"], row["variant"]) != (
            n, b, "shifted" if n % 2 else "stable"
        ):
            raise ValueError("Mismatched schedule")
    sorted_rows = sorted(rows, key=lambda a: (a["case"], a["sampling"]))
    if [(r["case"], r["sampling"]) for r in sorted_rows] != [
        (i, b) for i in range(16) for b in (False, True)
    ]:
        raise ValueError("Missing, repeated or unexpected trial")
    for r in sorted_rows:
        if (
            any(
                type(r[k]) is not int or not 0 <= r[k] < BUDGET
                for k in ("correct", "missed", "supported", "distinct_reads", "unsupported")
            )
            or r["correct"] + r["missed"] != r["supported"]
            or r["supported"] > r["distinct_reads"]
        ):
            raise ValueError("Unbalanced counts")
    return sorted_rows


def compare(first, last):
    before, after = (json.loads(p.read_bytes()) for p in (first, last))
    a, b = verify(before), verify(after)
    for key in ("source", "worker", "order", "budget"):
        if before["header"][key] != after["header"][key]:
            raise ValueError("Incompatible treatment")
    comparison = []
    for branch in (0, 1):
        x, y = a[branch::2], b[branch::2]
        values = [r["correct"] for pair in zip(x, y) for r in pair]
        summary = dict(
            sampling=bool(branch),
            correct=effects(values),
            unsupported=[sum(r["unsupported"] for r in rows) for rows in (x, y)],
            proven_in_reads=[sum(r["supported"] for r in rows) for rows in (x, y)],
            returned=[sum(r["correct"] for r in rows) for rows in (x, y)],
        )
        comparison.append(summary)
    return dict(
        source=before["header"]["source"],
        summaries=[sha256(p.read_bytes()).hexdigest() for p in (first, last)],
        comparison=comparison,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("last", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.first, args.last), indent=2, sort_keys=True))
