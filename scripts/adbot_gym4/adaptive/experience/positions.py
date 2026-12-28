"""Local study of prediction on English word occurrences. Zero business classes.

Each binary model is fit to a single-word label sequence, using no literal
word features. Mask the central EWT lexical observations on half of the
training presentations. Never train on an evaluation or publication decision.
"""

from collections import defaultdict
from hashlib import sha256
import argparse
import json
from math import exp
from pathlib import Path
import tempfile

from app.agent.adaptive.language import tags, DETERMINER, AUXILIARY
from .morphology import EWT, PUD, checked, coarse, flags
from ..parts_of_speech import TRAIN


def make_features(words, index, grammar, *, mask=False):
    state = {"bias"}
    for offset in (-2, -1, 0, 1, 2):
        i = index + offset
        if i < 0 or i >= len(words):
            state.add(f"{offset}.edge")
            continue
        word = words[i]
        readings = [] if offset == 0 and mask else tags(word)
        state.add(f"{offset}.major.{readings[0] if readings else '?'}")
        for tag in readings:
            state.add(f"{offset}.pos.{tag}")
        if grammar:
            for part, accepted in zip("NAV", grammar):
                if word in accepted:
                    state.add(f"{offset}.lex.{part}")
        for flag, present in (
            ("mark", not word.isalnum()),
            ("determiner", word in DETERMINER | {"our", "this"}),
            ("aux", word in AUXILIARY),
            ("plural", word.endswith("s")),
            ("ing", word.endswith("ing")),
            ("regular", word.endswith("ed")),
            ("nominal", word.endswith(("tion", "ment", "ness", "ity"))),
            ("adverb", word.endswith("ly")),
            ("attributive", word.endswith(("al", "ous", "ful", "less", "ive", "able"))),
        ):
            if present:
                state.add(f"{offset}.{flag}")
    return sorted(state)


def instances(text, role):
    for sent in text.strip().split("\n\n"):
        rows = [
            row
            for line in sent.splitlines()
            if len(row := line.split("\t")) == 10 and row[0].isdigit()
        ]
        words = [v[1].casefold() for v in rows]
        for i, w in enumerate(words):
            if (
                not coarse(w)
                or role == "predicate"
                and (not w.endswith("s") or w in AUXILIARY)
            ):
                continue
            if role == "predicate":
                positive = rows[i][4] == "VBZ" and rows[i][3] == "VERB"
            else:
                positive = rows[i][3] == "NOUN"
            endpoint = i + 1 == len(rows) or rows[i + 1][3] == "PUNCT"
            yield words, i, positive, endpoint


def learn(text, role, grammar):
    import pycrfsuite

    trainer = pycrfsuite.Trainer(verbose=False)
    n = 0
    for words, i, positive, _ in instances(text, role):
        for mask in (True, False):
            trainer.append(
                [make_features(words, i, grammar, mask=mask)],
                ["yes" if positive else "no"],
            )
        n += 1
    trainer.set_params({"c1": 0.75, "c2": 0.35, "max_iterations": 90})
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "model")
        trainer.train(path)
        reader = pycrfsuite.Tagger()
        reader.open(path)
        weights = defaultdict(float)
        for (feature, val), coeff in sorted(reader.info().state_features.items()):
            weights[feature] += coeff if val == "yes" else -coeff
        reader.close()
    return dict(
        role=role,
        examples=n,
        backoff=grammar is not None,
        weights={k: round(v, 6) for k, v in weights.items()},
    )


def estimate(weights, features):
    score = sum(weights.get(f, 0) for f in features)
    return 1 / (1 + exp(-score))


def compare(data, model, grammar):
    groups = defaultdict(list)
    for words, i, positive, end in instances(data, model["role"]):
        p = estimate(model["weights"], make_features(words, i, grammar))
        item = (int(positive), p)
        groups["all"].append(item)
        if not tags(words[i]):
            groups["unseen"].append(item)
        if end:
            groups["endpoint"].append(item)
    result = {}
    for key, pairs in groups.items():
        result[key] = dict(
            n=len(pairs),
            positive=sum(t for t, p in pairs),
            brier=sum((p - t) ** 2 for t, p in pairs) / len(pairs),
            at={
                str(c): [
                    sum(t for t, p in pairs if p >= c),
                    sum(p >= c for t, p in pairs),
                ]
                for c in (0.5, 0.75, 0.9, 0.95, 0.97, 0.99)
            },
        )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ewt", type=Path)
    cli.add_argument("eng", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--pud", type=Path)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=False)
    eng = flags(args.eng)[:3]
    report = {}
    for use in (True, False):
        for role in ("predicate", "noun"):
            key = role + str(int(use))
            grammar = eng if use else None
            trained = learn(
                checked(args.ewt / "en_ewt-ud-train.conllu", TRAIN), role, grammar
            )
            data = json.dumps(trained, sort_keys=True, separators=(",", ":")).encode()
            (args.out / f"{key}.json").write_bytes(data)
            results = dict(
                train=trained["examples"],
                size=len(data),
                digest=sha256(data).hexdigest(),
                dev=compare(
                    checked(args.ewt / "en_ewt-ud-dev.conllu", EWT), trained, grammar
                ),
            )
            if args.pud:
                results["pud"] = compare(checked(args.pud, PUD), trained, grammar)
            print(
                key,
                results["train"],
                results["size"],
                results["dev"]["unseen"],
                flush=True,
            )
            report[key] = results
    (args.out / "scores.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
