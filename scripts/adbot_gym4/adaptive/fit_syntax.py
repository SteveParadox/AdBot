"""Optional training and grouped evaluation. CRFsuite is only needed to fit the structural control."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from app.agent.adaptive import syntax
from ..frozen import canonical, digest, parse
from .grade import roles, ROLES, ratio
from .scope import prepare

CATEGORIES = {
    "R": "mandatory",
    "T": "mandatory",
    "P": "optional",
    "Q": "coverage",
    "F": "fields",
}


def unmark(line):
    spans = []
    request = ""
    last = 0
    for m in re.finditer(r"\[([TRQFP]):([^\[\]\n]+?)\]", line):
        request += line[last : m.start()]
        spans.append((m[1], len(request), len(request) + len(m[2])))
        request += m[2]
        last = m.end()
    request += line[last:]
    if (
        "[" in request
        or "]" in request
        or sum(role == "T" for role, *_ in spans) != 1
        or not request.strip()
        or any(request[a:b].strip() != request[a:b] for _, a, b in spans)
    ):
        raise ValueError("Invalid annotation")
    return request, spans


def parse_lines(path):
    seen = set()
    for index, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
        if line.strip():
            try:
                request, spans = unmark(line)
            except ValueError as exc:
                raise ValueError(f"Check annotation at line {index}") from exc
            if request in seen:
                raise ValueError("Repeated request")
            seen.add(request)
            yield request, spans


def sequence(text, spans):
    tokens = syntax.tokenize(text)
    labels = []
    used = 0
    for word in tokens:
        role = "O"
        for tag, a, b in spans:
            if b > word.start and a < word.end:
                if a > word.start or b < word.end or role != "O":
                    raise ValueError("Span ends inside a token")
                role = ("B" if a == word.start else "I") + tag
                used += int(a == word.start)
        labels.append(role)
    if used != len(spans):
        raise ValueError("Empty span")
    return syntax.features(tokens), labels


def groups(text, pred):
    out = {k: [] for k in ROLES}
    for tag, start, end in pred:
        out[CATEGORIES[tag]].append(text[start:end])
    return out


def fit(paths):
    import pycrfsuite

    trainer = pycrfsuite.Trainer(verbose=False)
    count = 0
    for path in paths:
        for i, row in enumerate(parse_lines(path), 1):
            try:
                vectors, labels = sequence(*row)
            except ValueError as exc:
                raise ValueError(f"Invalid boundaries, request {i}") from exc
            trainer.append(vectors, labels)
            count += 1
    # Fixed before viewing validation. No content words, learned synonym tables or outcome labels.
    params = {
        "c1": 0.25,
        "c2": 0.1,
        "max_iterations": 160,
        "feature.possible_transitions": True,
    }
    trainer.set_params(params)
    with TemporaryDirectory() as tmp:
        file = str(Path(tmp) / "model.bin")
        trainer.train(file)
        tagger = pycrfsuite.Tagger()
        tagger.open(file)
        info = tagger.info()
        labels = tagger.labels()
        mat = [[info.transitions.get((a, b), 0.0) for a in labels] for b in labels]
        emission = defaultdict(list)
        for (key, label), weight in sorted(info.state_features.items()):
            emission[key].append((labels.index(label), weight))
        model = dict(
            labels=labels,
            weights=emission,
            transitions=mat,
            params=params,
            n=count,
            source=[digest(path.read_bytes()) for path in paths],
            version=1,
        )
        disagreements = 0
        for path in paths:
            for row in parse_lines(path):
                x, _ = sequence(*row)
                disagreements += int(tagger.tag(x) != syntax.decode(model, x))
        tagger.close()
        if disagreements:
            raise ValueError(f"{disagreements} sequences differ in serving")
    return model


def evaluate(path, model, *, grammar=False):
    if path in {"phase1", "language"}:
        (xs, ys), commitments = prepare(path)
        tests = {
            x["objective"]: {k: y[k] for k in ROLES}
            for x, y in zip(xs, ys, strict=True)
        }
    else:
        source = Path(path)
        tests = {q: groups(q, t) for q, t in parse_lines(source)}
        commitments = digest(source.read_bytes())
    if commitments in model["source"]:
        raise ValueError("Self-scoring is not evaluation")
    counts = {k: Counter() for k in ROLES}
    exact = 0
    errors = 0
    invalid = 0
    rows = []
    from app.agent.adaptive.requirements import compile_request

    for query, key in tests.items():
        if grammar:
            try:
                ev = compile_request(query)
                predicted = ev.roles()
                invalid += int(bool(ev.clarification))
            except ValueError:
                errors += 1
                predicted = {k: [] for k in ROLES}
        else:
            found = syntax.spans(query, model)
            predicted = groups(query, found)
            invalid += int(sum(tag == "T" for tag, *_ in found) != 1)
        measured = roles(dict(objective=query), key, dict(roles=predicted))
        row_correct = True
        for k, x in measured.items():
            row_correct &= not x["missed"] and not x["invented"]
            counts[k].update({k: v for k, v in x.items() if type(v) is int})
            counts[k]["missed"] += len(x["missed"])
            counts[k]["invented"] += len(x["invented"])
            counts[k]["exact"] += int(not x["missed"] and not x["invented"])
        rows.append(dict(id=digest(query.encode()), changes=measured))
        exact += int(row_correct)
    return dict(
        commitments=commitments,
        model=digest(canonical(model)) if not grammar else "grammar",
        exact=ratio(exact, len(tests)),
        errors=errors,
        ambiguous=invalid,
        roles=counts,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs="+", type=Path)
    parser.add_argument("--test")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.train:
        if args.test:
            parser.error("Separate fitting and evaluation")
        model = fit(args.train)
        with args.model.open("xb") as out:
            out.write(canonical(model))
        print(model["n"], len(model["weights"]), digest(args.model.read_bytes()))
    elif args.test and args.out:
        model = parse(args.model.read_bytes())
        measurements = {
            name: evaluate(args.test, model, grammar=name == "grammar")
            for name in ("grammar", "tagger")
        }
        with args.out.open("xb") as out:
            out.write(canonical(measurements) + b"\n")
        for k, v in measurements.items():
            print(k, v["exact"], v["errors"], v["ambiguous"], v["roles"])
    else:
        parser.error("Supply training sources or --test and --out")
