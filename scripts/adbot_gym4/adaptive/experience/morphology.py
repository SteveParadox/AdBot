"""Compare grammatical backoff before changing the product.

The corpus is a *development diagnostic* for head readings. It does not
represent product qualification. No corpus text is emitted by evaluation.
"""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

from ..irregular import INPUT, VERSION

PUD = "befc5e901b58732f2308b1aac5cdd804d938362ab31c9fe400c61c28e8e155d8"
EWT = "ebd876f58675824910a380e1c28145739856a0d595fc44851d577d0e7047f356"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Unexpected grammar corpus")
    return data.decode()


def coarse(word):
    return 2 <= len(word) <= 32 and word.isalpha() and word.isascii() and word.islower()


def lexicon(data):
    noun, ambiguous, verb, adj = set(), set(), set(), set()
    for line in data.splitlines():
        row = line.split("\t")
        if len(row) != 3 or not all(map(coarse, row[:2])):
            continue
        base, token, tag = row
        if tag in {"N;SG", "N;PL"}:
            noun.add(token)
        elif tag.startswith("ADJ"):
            adj.add(token)
        elif tag == "V;PRS;3;SG":
            verb.add(token)
        elif tag.startswith("V;") and "PTCP" not in tag:
            ambiguous.add(token)
    # Identification of a possible nominal reading is independent of
    # whether the *phrase* or the sentence is usable evidence.
    return noun, adj, verb, ambiguous


def flags(path):
    return lexicon(checked(path, INPUT))


def examples(text):
    """One endpoint per surface word. Exclude punctuation and segmentation rows."""
    from app.agent.adaptive.language import tags
    from app.agent.adaptive.predicates import forms

    for sentence in text.strip().split("\n\n"):
        words = [
            row
            for line in sentence.splitlines()
            if len(row := line.split("\t")) == 10 and row[0].isdigit()
        ]
        for i, (_, word, _, pos, xpos, _, head, rel, *_) in enumerate(words):
            token = word.casefold()
            if not coarse(token):
                continue
            known = any(t in {"NN", "NNS"} for x in forms(token) for t in tags(x))
            # A title and a short modifier + head fragment have different
            # risks. This proxy marks dependencies for scoring only.
            last = i + 1 == len(words) or words[i + 1][3] == "PUNCT"
            yield token, known, not tags(token), pos, xpos, last


def assess(source, lex):
    noun, adj, verb, ambiguous = lex
    rows = {}
    for w, known, rare, pos, xpos, last in examples(source):
        selected = dict(
            direct=known,
            observed=known or w in noun,
            nonadj=known or w in noun and w not in adj,
            strict=known
            or w in noun
            and w not in adj
            and w not in ambiguous
            and w not in verb,
            finite=w in verb,
            predicative=w in verb and w not in noun,
        )
        for group in (
            "all",
            "unseen" if rare else "tagged",
            "endpoint" if last else "internal",
        ):
            for approach, positive in selected.items():
                counts = rows.setdefault(group, {}).setdefault(approach, Counter())
                truth = (
                    xpos == "VBZ"
                    if approach in {"finite", "predicative"}
                    else pos == "NOUN"
                )
                counts["n"] += 1
                counts["positive"] += truth
                counts["predicted"] += positive
                counts["tp"] += positive and truth
                if positive and not truth:
                    counts["unexpected_" + pos] += 1
    return rows


def build(lex):
    noun, adj, verb, _ = lex
    # One-byte grammatical features. N excludes ambiguous adjective forms.
    # A plural can independently have the shape of a present predicate.
    import gzip

    roles = {}
    for key, terms in [("N", noun - adj), ("S", verb), ("A", adj)]:
        for term in terms:
            roles[term] = roles.get(term, "") + key
    meta = dict(
        derived_from="UniMorph English, source credited to Wikipedia contributors",
        attribution="UniMorph contributors, English morphological paradigms",
        license="https://creativecommons.org/licenses/by-sa/3.0/",
        source="https://github.com/unimorph/eng/blob/" + VERSION + "/eng",
        revision=VERSION,
        sha256=INPUT,
        modification=(
            "Lowercase alphabetic ASCII forms and bases of length 2-32. "
            "Possible morphological readings only. N = singular or plural noun "
            "without adjectival form, S = third person singular present verb, A = adjective."
        ),
    )
    header = json.dumps(meta, sort_keys=True, separators=(",", ":"))
    data = "\n".join(
        [header, *(word + "\t" + roles[word] for word in sorted(roles)), ""]
    ).encode("ascii")
    out = gzip.compress(data, compresslevel=9, mtime=0)
    # Python <3.13 exposes the host OS tag. Always publish OS=unknown.
    return out[:9] + b"\xff" + out[10:], len(data), len(roles)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("eng", type=Path)
    cli.add_argument("dev", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--pud", type=Path)
    cli.add_argument("--write", type=Path)
    args = cli.parse_args()
    lex = flags(args.eng)
    data, raw, terms = build(lex)
    meta = dict(
        raw=raw, packed=len(data), sha256=sha256(data).hexdigest(), entries=terms
    )
    report = dict(lexicon=meta, dev=assess(checked(args.dev, EWT), lex))
    if args.pud:
        report.update(pud=assess(checked(args.pud, PUD), lex))
    if args.write:
        args.write.write_bytes(data)
    with args.out.open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(meta)
    for key in ("dev", "pud"):
        if key not in report:
            continue
        for segment in ("all", "unseen", "endpoint"):
            print(
                key,
                segment,
                {
                    name: (r["tp"], r["predicted"], r["positive"])
                    for name, r in report[key][segment].items()
                },
            )
