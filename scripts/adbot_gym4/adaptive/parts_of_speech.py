"""Build an English grammar aid from public syntactic annotations.

No examples, entity names, subject classes, judgments or domain features.
The same rules apply to every word in the train partition.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

REVISION = "491be069d36e378f67c29f183699eea88308ea42"
TRAIN = "fa6b2c9fc048273ee52f9609bcdc5880df366b6b72847e01a353259ea78c2a37"


def build(data):
    if hashlib.sha256(data).hexdigest() != TRAIN:
        raise ValueError("Expected en_ewt-ud-train.conllu at " + REVISION)
    forms = defaultdict(Counter)
    for line in data.decode("utf8").splitlines():
        row = line.split("\t")
        if len(row) != 10 or not row[0].isdigit():
            continue
        _, word, lemma, tag, pos = row[:5]
        if not word.isalpha() or not lemma.isalpha() or tag in {"PROPN", "X", "SYM"}:
            continue
        forms[word.casefold()][pos] += 1
        if tag == "VERB" and pos.startswith("VB"):
            forms[lemma.casefold()]["VB"] += 1
        if tag == "NOUN" and pos == "NNS":
            forms[lemma.casefold()]["NN"] += 1
    # Only the observed tag set, in frequency order, is needed.
    return (
        json.dumps(
            {
                "derived_from": "Universal Dependencies English Web Treebank, training annotations only",
                "revision": REVISION,
                "source": "https://github.com/UniversalDependencies/UD_English-EWT/tree/"
                + REVISION,
                "attribution": "Annotations © 2013-2021 The Board of Trustees of The Leland Stanford Junior University",
                "modification": "Aggregate English part-of-speech statistics across alphabetic forms and base forms",
                "license": "https://creativecommons.org/licenses/by-sa/4.0/",
                "parts": {
                    w: " ".join(tag for tag, _ in counts.most_common())
                    for w, counts in forms.items()
                },
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("conllu", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    content = build(args.conllu.read_bytes())
    args.output.write_bytes(content)
    print(len(content), hashlib.sha256(content).hexdigest())
