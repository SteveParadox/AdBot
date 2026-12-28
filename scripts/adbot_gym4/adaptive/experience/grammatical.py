"""Build the offline grammatical reading table and reproduce its controls.

Read original YAML on an isolated experiment host. No model inference, task
examples, semantic classes, sense mappings or related terms enter the table.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from .morphology import EWT, PUD, checked, coarse, examples

REVISION = "31eff7383c1e4e23e795047ee6ffa5299cc21155"
SOURCE = "300bc55a42602859f548975791d6e273fc9e9749879ad31b00d00f29239dd337"
NOTICE = "88104f5168235f4d74eda694e9970a30554fa517acfc2b223cc213436c0375c7"


def collect(folder: Path):
    import yaml
    from app.agent.adaptive.language import NEGATIVE

    paths = [
        p
        for p in sorted((folder / "src/yaml").glob("*.yaml"))
        if p.name.startswith(("noun.", "verb.", "adj.", "adv."))
    ]
    digest = sha256()
    for p in paths:
        digest.update(p.name.encode() + b"\x00" + p.read_bytes())
    if digest.hexdigest() != SOURCE:
        raise ValueError("Unrecognised inventory")

    def entries(p):
        return yaml.load(p.read_bytes(), Loader=yaml.CSafeLoader)

    risk = NEGATIVE.union(
        form
        for entry in entries(folder / "src/yaml/adv.temporal.yaml").values()
        for form in entry["members"]
        if form.endswith("ly") and coarse(form)
    )
    parents = {}
    senses = defaultdict(set)
    lex = defaultdict(set)
    for p in paths:
        if p.name.startswith("adv."):
            continue
        for sense, entry in entries(p).items():
            key = {"n": "N", "v": "V", "a": "A", "s": "A"}[entry["partOfSpeech"]]
            if key == "N":
                parents[sense] = entry.get("hypernym", []) + entry.get(
                    "instance_hypernym", []
                )
            hazard = key == "A" and not risk.isdisjoint(
                re.findall("[a-z]+", " ".join(entry["definition"]).casefold())
            )
            for term in entry["members"]:
                if coarse(term):
                    lex[term].add(key)
                    if hazard:
                        lex[term].add("Q")
                    if key == "N":
                        senses[term].add(sense)

    from functools import lru_cache

    @lru_cache(maxsize=None)
    def concrete(key):
        # The upper ontology distinguishes physical existence from
        # abstraction. No lower taxonomy, sibling or lexical link is used.
        return key == "00001930-n" or any(concrete(parent) for parent in parents[key])

    for term, keys in senses.items():
        count = sum(concrete(k) for k in keys)
        if count:
            lex[term].add("C")
        if count * 2 >= len(keys):
            lex[term].add("P")
    return {word: "".join(sorted(bits)) for word, bits in lex.items()}


def build(path):
    roles = collect(path)
    meta = dict(
        attribution="Open English Wordnet Team 2019-present and Princeton University. WordNet 3.1 copyright 2011.",
        licence="https://creativecommons.org/licenses/by/4.0/",
        disclaimer=checked(path / "WNDB_License.txt", NOTICE),
        location="https://github.com/globalwordnet/english-wordnet/tree/" + REVISION,
        revision=REVISION,
        sha256=SOURCE,
        changes=(
            "Extracted possible part-of-speech readings of lowercase ASCII lemmas of 2-32 letters. "
            "A adjective including satellite, N noun, V verb, C at least one concrete noun reading, "
            "P at least half of noun readings concrete, Q adjective with potential "
            "negation or temporal adverb in -ly in at least one gloss. No lexical relations."
        ),
    )
    readings = [word + ":" + roles[word] for word in sorted(roles)]
    content = (
        json.dumps(dict(meta, readings=readings), sort_keys=True, separators=(",", ":"))
        + "\n"
    )
    return content.encode("ascii"), roles


def assess(corpus, table):
    from app.agent.adaptive.predicates import forms

    result = {}
    for word, known, rare, pos, xpos, last in examples(corpus):
        variants = forms(word) if word.endswith("s") else {word}
        flags = set("".join(table.get(v, "") for v in variants))
        noun = "N" in flags
        third = word.endswith("s") and any(
            "V" in table.get(v, "") for v in variants - {word}
        )
        predictions = dict(
            direct=known,
            observed=known or noun,
            nonadj=known or noun and "A" not in flags,
            strict=known or noun and "A" not in flags and "V" not in flags,
            finite=third,
            predicative=third and not noun,
        )
        for group in (
            "all",
            "unseen" if rare else "tagged",
            "endpoint" if last else "internal",
        ):
            for method, pred in predictions.items():
                cell = result.setdefault(group, {}).setdefault(method, Counter())
                label = (
                    xpos == "VBZ"
                    if method in {"finite", "predicative"}
                    else pos == "NOUN"
                )
                cell.update(n=1, positive=label, tp=pred and label, predicted=pred)
                if pred and not label:
                    cell["unexpected_" + pos] += 1
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("scores", type=Path)
    parser.add_argument("--pud", type=Path)
    args = parser.parse_args()
    binary, roles = build(args.source)
    meta = dict(
        entries=len(roles),
        raw=len(binary),
        sha256=sha256(binary).hexdigest(),
        counts=Counter(roles.values()),
    )
    print(meta)
    args.destination.write_bytes(binary)
    report = dict(lexicon=meta, dev=assess(checked(args.dev, EWT), roles))
    if args.pud:
        report.update(pud=assess(checked(args.pud, PUD), roles))
    with args.scores.open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    for key in ("dev", "pud"):
        if key in report:
            for group in ("all", "unseen", "endpoint"):
                print(
                    key,
                    group,
                    {
                        m: (r["tp"], r["predicted"], r["positive"])
                        for m, r in report[key][group].items()
                    },
                )
