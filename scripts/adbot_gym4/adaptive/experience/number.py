"""Measure ambiguity from attested singular and plural morphology.

Encode the pinned inflection table as independent grammatical flags
ordered by the same lemmas as the reading table. Lack of a recorded
plural is never evidence for the sense of a word.
"""

from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

from ..irregular import INPUT, VERSION
from .morphology import checked, coarse

GRAMMAR = "9d71a0613c6a5fa723744de3540799764bbbcc5c32b180e72afb0c42503ad542"


def build(eng, grammar):
    readings = json.loads(checked(grammar, GRAMMAR))["readings"]
    singular = set()
    plural = set()
    for line in checked(eng, INPUT).splitlines():
        r = line.split("\t")
        if len(r) != 3 or not coarse(r[0]):
            continue
        base, word, key = r
        if key == "N;SG" and base == word:
            singular.add(base)
        if key == "N;PL" and word not in {"countable", "uncountable"}:
            plural.add(base)
    words = [r.partition(":")[0] for r in readings]
    flags = "".join(
        "p" if word in plural else "s" if word in singular else "-" for word in words
    )
    obj = dict(
        derived_from="UniMorph English, credited by the project to Wikipedia contributors",
        attribution="UniMorph contributors, English morphological paradigms",
        license="https://creativecommons.org/licenses/by-sa/3.0/",
        source="https://github.com/unimorph/eng/blob/" + VERSION + "/eng",
        revision=VERSION,
        sha256=INPUT,
        modification=(
            "Noun number observations indexed in grammatical.json order. "
            "p attested N;PL excluding countable and uncountable markers, "
            "s attested N;SG only, - neither. No nominal senses encoded."
        ),
        index=GRAMMAR,
        numbers=flags,
    )
    print(Counter(flags))
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "ascii"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("index", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    binary = build(args.source, args.index)
    args.out.write_bytes(binary)
    print(sha256(binary).hexdigest(), len(binary))
