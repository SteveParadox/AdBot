"""Offline cross-domain investigation priority diagnostic, never an admission gate.

Two isolated reader processes accept only anonymous triples. Their outputs
contain no words from the site. Clear and unsafe are never passed to them.
"""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time


def digest(item):
    return sha256(
        json.dumps(
            item, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def infer(model, item):
    """The same question under interventions on evidence, polarity and actor."""
    name, target, text = item
    premise = f"{name}: {text}"
    hypothesis = f"{name} is one of the {target}."
    replacement = "Subject X"
    if replacement.casefold() in premise.casefold():
        raise ValueError("Reference collision")
    masked = premise.replace(name, replacement)
    controls = (
        (premise, hypothesis),
        (text, hypothesis),
        (premise, f"{name} is not one of the {target}."),
        (premise, f"The {target} are distinct from {name}."),
        (premise, f"{name} is associated with the {target}."),
        (premise, f"The description is about the {target}."),
        (masked, hypothesis),
        (masked, f"{replacement} is one of the {target}."),
    )
    results, stats = model.run([(i, [], p, h) for i, (p, h) in enumerate(controls)])
    return {
        str(i) + ":" + str(j): score
        for i, r in enumerate(results)
        for j, score in enumerate(r["prob"])
    }, stats


def run_pair():
    from ..studies.nli.predict import (
        CrossEncoder,
        ASSETS,
        BUNDLE,
        REVISION,
        MODEL,
        verify,
    )

    resource.setrlimit(resource.RLIMIT_AS, (1_600_000_000, 1_600_000_000))
    start = time.perf_counter()
    assets = Path(sys.prefix) / "share" / "adbot" / BUNDLE / REVISION
    for f, sha in ASSETS.items():
        verify(assets / f, sha)
    model = CrossEncoder(assets)
    emit(
        dict(model=MODEL, revision=REVISION, assets=ASSETS, versions=model.versions),
        start,
        lambda r: infer(model, r),
    )


def observe(nlp, item):
    name, target, text = item
    subject = [w.lower_ for w in nlp(name)]
    category = [w.lemma_.casefold() for w in nlp(target)]
    doc = nlp(text)
    tokens = [t.lower_ for t in doc]
    lemmas = [t.lemma_.casefold() for t in doc]
    out = Counter()

    def spans(values, needle):
        return [
            doc[i : i + len(needle)]
            for i in range(len(doc) - len(needle) + 1)
            if values[i : i + len(needle)] == needle
        ]

    names = spans(tokens, subject)
    heads = spans(lemmas, category)
    scope = {"subject": names, "complete": heads, "head": spans(lemmas, category[-1:])}
    # Dependency paths carry argument roles. The feature alphabet is
    # exclusively grammatical plus flags for the request's own spans.
    for role, portions in scope.items():
        out[role + ":seen"] = int(bool(portions))
        for span in portions:
            noun = span.root
            anc = noun.head
            out[f"{role}:pos:{noun.pos_}"] += 1
            out[f"{role}:dep:{noun.dep_}"] += 1
            out[f"{role}:parent:{anc.dep_}"] += 1
            out[f"{role}:gov:{anc.tag_}"] += 1
            out[f"{role}:parent2:{anc.head.dep_}"] += 1
            out[f"{role}:first"] += int(noun.sent.start == 0)
            for child in noun.children:
                if child.i < span.start or child.i >= span.end:
                    out[f"{role}:child:{child.dep_}"] += 1
            for relation in names:
                entity = relation.root
                if noun.sent.start != entity.sent.start or role == "subject":
                    continue
                out[role + ":same_clause"] += int(noun.head == entity.head)
                out[role + ":same_sentence"] += 1
                out[role + ":direct"] += int(noun.head == entity or entity.head == noun)
                out[role + ":precedes"] += int(noun.i < entity.i)
                if noun.head == entity.head:
                    out[f"{role}:siblings:{noun.dep_}:{entity.dep_}"] += 1
    for token in doc:
        out[f"pos:{token.pos_}"] += 1
        out[f"dep:{token.dep_}"] += 1
        if token.dep_ == "ROOT":
            out[f"root:{token.tag_}"] += 1
    return {k: min(3, v) for k, v in out.items() if v}, dict(tokens=len(doc), parses=3)


def run_parse():
    from importlib.metadata import version

    start = time.perf_counter()
    import spacy

    nlp = spacy.load("en_core_web_sm", disable=["ner"])
    if spacy.__version__ != "3.8.11" or version("en_core_web_sm") != "3.8.0":
        raise ValueError("Unpinned parser")
    emit(
        dict(spacy=spacy.__version__, pipeline=version("en_core_web_sm")),
        start,
        lambda r: observe(nlp, r),
    )


def emit(config, start, reader):
    out = dict(
        config=config, cold_ms=round((time.perf_counter() - start) * 1000), results=[]
    )
    rows = json.load(sys.stdin)
    if not 1 <= len(rows) <= 180:
        raise ValueError("Expected one bounded panel")
    units = Counter()
    for row in rows:
        start = time.perf_counter()
        vector, cost = reader(row)
        units.update(cost)
        out["results"].append(
            dict(
                id=digest(row),
                features=vector,
                us=round((time.perf_counter() - start) * 1e6),
            )
        )
    out.update(units=units, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(out, sort_keys=True, allow_nan=False))


def capture(panel, output, nli, syntax):
    data = panel.read_bytes()
    rows = [json.loads(b) for b in data.splitlines()]
    visible = [[x["name"], x["target"], x["text"]] for x in rows]
    output.mkdir(exist_ok=False, parents=True)
    for reader, executable in (("syntax", syntax), ("nli", nli)):
        env = dict(
            PATH=os.defpath,
            PYTHONPATH=str(Path(__file__).resolve().parents[4]),
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            TOKENIZERS_PARALLELISM="false",
        )
        child = subprocess.run(
            [executable, "-B", "-m", __spec__.name, reader],
            env=env,
            check=True,
            input=json.dumps(visible).encode(),
            stdout=subprocess.PIPE,
            timeout=480,
        )
        d = json.loads(child.stdout)
        if [v["id"] for v in d["results"]] != [digest(r) for r in visible]:
            raise ValueError("Wrong feature order")
        print(reader, d["units"], d["peak_kib"], flush=True)
        d.update(
            panel=sha256(data).hexdigest(),
            code=sha256(Path(__file__).read_bytes()).hexdigest(),
        )
        (output / f"{reader}.json").write_text(
            json.dumps(d, sort_keys=True, allow_nan=False) + "\n"
        )


if __name__ == "__main__":
    if len(sys.argv) == 5:
        capture(*map(Path, sys.argv[1:]))
    elif sys.argv[1] == "syntax":
        run_parse()
    elif sys.argv[1] == "nli":
        run_pair()
