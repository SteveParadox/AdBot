"""Build only non-regular English simple past morphology, separate from code."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path


VERSION = "66e0e9e8e2dcd196da081a25a48e5c1fe3d8b49b"
INPUT = "20a191cefdc7cad6fa74b00f49d6f658684f17b14541aae372e5a3d5a8c15c67"


def build(data):
    if hashlib.sha256(data).hexdigest() != INPUT:
        raise ValueError("Expected the pinned UniMorph English inflection table")
    pairs = defaultdict(set)
    for line in data.decode("utf8").splitlines():
        cols = line.split("\t")
        if len(cols) != 3 or cols[-1] != "V;PST":
            continue
        base, past = cols[:2]
        if (
            base == past
            or past.endswith("ed")
            or any(
                not (
                    term.isascii()
                    and term.isalpha()
                    and term.islower()
                    and len(term) <= 48
                )
                for term in (base, past)
            )
        ):
            continue
        pairs[past].add(base)
    meta = dict(
        derived_from="UniMorph English, credited by the project to Wikipedia contributors",
        attribution="UniMorph contributors, English morphological paradigms",
        license="https://creativecommons.org/licenses/by-sa/3.0/",
        source="https://github.com/unimorph/eng/blob/" + VERSION + "/eng",
        revision=VERSION,
        sha256=INPUT,
        modification="Alphabetic V;PST readings of length up to 48 excluding unchanged or -ed forms. Grouped and sorted.",
        readings={form: sorted(bases) for form, bases in pairs.items()},
    )
    return (json.dumps(meta, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "ascii"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("eng", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    snapshot = build(args.eng.read_bytes())
    args.out.write_bytes(snapshot)
    print(hashlib.sha256(snapshot).hexdigest(), len(snapshot))
