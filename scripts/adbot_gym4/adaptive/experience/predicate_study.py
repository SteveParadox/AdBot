"""Is a following -s form a present predicate? EWT development-only cost/precision study.

Do not use EWT test here for tuning. Discard the model unless a fixed
high precision threshold preserves the recall of the direct reader.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import exp
from pathlib import Path
from tempfile import TemporaryDirectory

from app.agent.adaptive.language import AUXILIARY, DETERMINER, tags
from app.agent.adaptive.nominals import inflected_predicate
from app.agent.adaptive.predicates import forms
from ..parts_of_speech import TRAIN

HASH = dict(
    train=TRAIN,
    dev="ebd876f58675824910a380e1c28145739856a0d595fc44851d577d0e7047f356",
    test="5b5df91ca23677345b941dc58d81617753e0d2d8bee12094e2a25cead3c18973",
)


def features(words, index, masked=False):
    row = set()
    for d in (-3, -2, -1, 0, 1, 2, 3):
        i = index + d
        if not 0 <= i < len(words):
            row.add(f"{d}_edge")
            continue
        word = words[i]
        hints = [] if masked and d == 0 else tags(word)
        row.add(f"{d}_first_{hints[0] if hints else 'empty'}")
        for t in hints:
            row.add(f"{d}_{t}")
        for flag, yes in (
            ("article", word in DETERMINER | {"this"}),
            ("aux", word in AUXILIARY),
            ("mark", not word.isalnum()),
            ("noun", word.endswith("s")),
            ("progressive", word.endswith("ing")),
            ("past", word.endswith("ed")),
            ("adverb", word.endswith("ly")),
        ):
            if yes:
                row.add(f"{d}_{flag}")
    if any("VB" in tags(w) for w in forms(words[index])):
        row.add("inflection")
    return sorted(row)


def corpus(root, split):
    data = (root / f"en_ewt-ud-{split}.conllu").read_bytes()
    if sha256(data).hexdigest() != HASH[split]:
        raise ValueError("EWT version mismatch")
    for lines in data.decode().split("\n\n"):
        tokens = [t for line in lines.splitlines() if len(t := line.split("\t")) == 10 and t[0].isdigit()]
        words = [t[1].casefold() for t in tokens]
        for i, (word, token) in enumerate(zip(words, tokens)):
            if word.isalpha() and word.endswith("s") and word not in AUXILIARY and i:
                yield words, i, token[4] == "VBZ" and token[3] == "VERB"


def train(root):
    import pycrfsuite

    trainer = pycrfsuite.Trainer(verbose=False)
    count = 0
    for words, i, truth in corpus(root, "train"):
        for hidden in (True, False):
            trainer.append([features(words, i, hidden)], ["yes" if truth else "no"])
        count += 1
    trainer.set_params({"c1": 0.5, "c2": 0.25, "max_iterations": 140})
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "predicate.bin")
        trainer.train(path)
        learner = pycrfsuite.Tagger()
        learner.open(path)
        weights = defaultdict(float)
        for (feature, value), coefficient in sorted(learner.info().state_features.items()):
            weights[feature] += coefficient if value == "yes" else -coefficient
        learner.close()
    return dict(n=count, weights=weights)


def estimate(model, words, i):
    return 1 / (1 + exp(-sum(model["weights"].get(f, 0) for f in features(words, i))))


def report(root, split, model):
    scores = defaultdict(list)
    for words, i, truth in corpus(root, split):
        p = estimate(model, words, i)
        direct = inflected_predicate(words[i:])
        outcome = (int(truth), int(direct), p)
        scores["all"].append(outcome)
        if not tags(words[i]):
            scores["no_tag"].append(outcome)
        if i >= 2 and words[i-2] in ("a", "an", "the", "this"):
            scores["determiner"].append(outcome)
    output = {}
    for key, cases in scores.items():
        actual = sum(t for t, _, _ in cases)
        rows = {}
        for level in (None, .5, .9, .95, .97, .99):
            predicted = [(t, p) for t, d, p in cases if (p >= level if level else d)]
            n = len(predicted)
            true = sum(t for t, p in predicted)
            rows[str(level or "direct")] = dict(positive=n, tp=true, precision=true / n if n else None,
                                                recall=true / actual if actual else None)
        output[key] = dict(n=len(cases), p=actual, brier=sum((p-t)**2 for t, d, p in cases) / len(cases), at=rows)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    model = train(args.root)
    raw = json.dumps(model, separators=(",", ":"), sort_keys=True).encode()
    if args.write:
        args.write.write_bytes(raw)
    result = dict(parameters=len(model["weights"]), examples=model["n"], size=len(raw), digest=sha256(raw).hexdigest())
    for split in (["dev", "test"] if args.test else ["dev"]):
        result[split] = report(args.root, split, model)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
