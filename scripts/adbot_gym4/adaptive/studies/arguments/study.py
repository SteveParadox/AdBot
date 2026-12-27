"""Development-only comparison of English role linkage, with and without dependency parsing."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import distribution, version
import json
from math import ceil
import os
from pathlib import Path
import random
import re
from resource import RUSAGE_SELF, getrusage
import subprocess
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
MODEL = "en_core_web_sm"


def digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def lemma(token):
    return token.lemma_.casefold()


def ordered(words, query):
    """Subsequence baseline with active, passive and dative alternations."""
    a, v, p, r = query
    templates = (
        [(a, v, p), (p, "be", v, "by", a)]
        if not r
        else [
            (a, v, r, p),
            (a, v, p, "to", r),
            (r, "be", v, p, "by", a),
            (p, "be", v, "to", r, "by", a),
            (p, "be", v, "by", a, "to", r),
        ]
    )
    for pattern in templates:
        stream = iter(words)
        if all(term in stream for term in pattern):
            return True
    return False


def additive(token):
    return any(c.dep_ == "cc" and c.lower_ == "and" for c in token.children)


def nominal_heads(tokens):
    return tokens | {c for t in tokens if additive(t) for c in t.children if c.dep_ == "conj"}


@dataclass
class Frame:
    verb: str
    actor: set
    patient: set
    indirect: set
    properties: set

    def matches(self, query):
        a, v, p, r = query
        return (
            self.verb == v
            and a in map(lemma, self.actor)
            and p in map(lemma, self.patient)
            and (not r or r in map(lemma, self.indirect))
        )


def bind(verb, expand):
    """Only grammatical links. No lexical verb tables or inferred valency."""
    kids = tuple(verb.children)
    subject = {t for t in kids if t.dep_ == "nsubj"}
    promoted = {t for t in kids if t.dep_ == "nsubjpass"}
    direct = {t for t in kids if t.dep_ == "dobj"}
    indirect = {t for t in kids if t.dep_ == "dative" and t.pos_ != "ADP"}
    props = {"verb"}
    if subject or promoted:
        props.add("subject")
        if direct:
            props.add("subject_and_object")
    if direct:
        props.add("direct_object")
    if expand and not (subject or promoted):
        parent = verb.head
        if verb.dep_ == "conj" and parent.pos_ == "VERB" and additive(parent):
            subject = {t for t in parent.children if t.dep_ == "nsubj"}
            promoted = {t for t in parent.children if t.dep_ == "nsubjpass"}
        if verb.dep_ == "acl":
            if verb.tag_ == "VBG":
                subject.add(parent)
            elif verb.tag_ == "VBN":
                promoted.add(parent)
    passive = bool(promoted) or any(t.dep_ == "auxpass" for t in kids)
    actor = set() if passive else subject
    patient = direct.copy()
    if passive:
        (indirect if direct else patient).update(promoted)
    for t in kids:
        if passive and t.dep_ in {"agent", "prep"} and t.lower_ == "by":
            actor.update(c for c in t.children if c.dep_ == "pobj")
        if patient and t.dep_ in {"dative", "prep"} and t.lower_ == "to":
            indirect.update(c for c in t.children if c.dep_ == "pobj")
    if expand:
        if verb.dep_ == "relcl":
            for role in (actor, patient, indirect):
                for t in role.copy():
                    if t.tag_ in {"WDT", "WP"}:
                        role.remove(t)
                        role.add(verb.head)
        actor, patient, indirect = map(nominal_heads, (actor, patient, indirect))
    if passive:
        props.add("passive_with_agent" if actor else "passive_without_agent")
    if actor:
        props.add("actor")
    if patient:
        props.add("patient")
    if indirect:
        props.add("indirect")
    if actor or patient:
        props.add("both" if actor and patient else "actor_only" if actor else "patient_only")
    if any(t.pos_ == "PRON" for t in actor):
        props.add("pronoun_actor")
    return Frame(lemma(verb), actor, patient, indirect, props)


def frames(doc, expand):
    return [bind(t, expand) for t in doc if t.pos_ == "VERB"]


def references(doc, entity):
    for match in re.finditer(re.escape(entity), doc.text):
        span = doc.char_span(*match.span())
        if span is not None:
            yield span


def links(frame, objectives, heads):
    shared = [q for q in objectives if q.verb == frame.verb]
    attrs = frame.properties.copy()
    if shared:
        attrs.add("shared_verb")
    for name in ("actor", "patient", "indirect"):
        role = getattr(frame, name)
        if role & heads:
            attrs.update({"entity_link", "entity_" + name})
            if shared:
                attrs.update({"entity_link_shared_verb", "entity_" + name + "_shared_verb"})
        if any(set(map(lemma, role)) & set(map(lemma, getattr(q, name))) for q in shared):
            attrs.add("shared_verb_and_" + name)
    return attrs


def panel(rows, parse, syntactic):
    counts = defaultdict(Counter)
    for objective, entity, passages in rows:
        qdoc = parse(objective)
        scopes = {}
        verbs = {lemma(t) for t in qdoc if t.pos_ == "VERB"}
        if syntactic:
            for arm in ("direct", "expanded"):
                goals = frames(qdoc, arm == "expanded")
                scopes[arm] = (goals, set())
                counts[arm + "_objectives"].update(set().union(*(f.properties for f in goals)))
                for f in goals:
                    counts[arm + "_objective_predicates"].update(f.properties)
        refs = set()
        for subject, text in passages:
            doc = parse(text)
            counts["totals"]["passages"] += 1
            mentions = list(references(doc, entity))
            surface = set()
            if subject == entity:
                surface.add("same_subject")
            if mentions:
                surface.add("mention")
                if any(t.pos_ == "VERB" and lemma(t) in verbs for t in doc):
                    surface.add("mention_shared_verb")
                if subject != entity:
                    surface.add("third_party_mention")
            if surface:
                surface.add("reference")
            counts["surface_passages"].update(surface)
            refs.update(surface)
            if not syntactic:
                continue
            heads = {span.root for span in mentions}
            for arm, (goals, row_stats) in scopes.items():
                flags = set()
                for f in frames(doc, arm == "expanded"):
                    properties = links(f, goals, heads)
                    counts[arm + "_predicates"].update(properties)
                    flags.update(properties)
                counts[arm + "_passages"].update(flags)
                row_stats.update(flags)
        counts["totals"]["rows"] += 1
        counts["surface_rows"].update(refs)
        for arm, (_, row_stats) in scopes.items():
            counts[arm + "_rows"].update(row_stats)
    return {"inputs_sha256": digest(rows), **counts}


def inputs(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            yield row["objective"], row["entity"], [(p["subject"], p["text"]) for p in row["passages"]]


def challenge():
    with (HERE / "probes.tsv").open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def worker(args):
    start = perf_counter()
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for name in ("OMP", "MKL", "OPENBLAS", "NUMEXPR", "BLIS"):
        os.environ[name + "_NUM_THREADS"] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    import spacy

    spacy.require_cpu()
    syntactic = args.worker == "parser"
    nlp = spacy.load(MODEL, exclude=["ner"] if syntactic else ["ner", "parser"])
    costs = {"import_load_s": round(perf_counter() - start, 4), "loaded_peak_kib": getrusage(RUSAGE_SELF).ru_maxrss}
    times = []
    signatures = []

    def parse(text):
        t = perf_counter()
        doc = nlp(text)
        times.append(1000 * (perf_counter() - t))
        signatures.append(digest([(w.text, w.lemma_) for w in doc]))
        return doc

    hits = defaultdict(list)
    matching_ms = Counter()
    for row in challenge():
        query = tuple(row[k] for k in ("actor", "verb", "patient", "recipient"))
        for side in ("target", "foil"):
            doc = parse(row[side])
            for arm in (("direct", "expanded") if syntactic else ("bag", "order")):
                t = perf_counter()
                if syntactic:
                    match = any(f.matches(query) for f in frames(doc, arm == "expanded"))
                else:
                    words = list(map(lemma, doc))
                    match = all(w in words for w in query if w) if arm == "bag" else ordered(words, query)
                matching_ms[arm] += 1000 * (perf_counter() - t)
                hits[arm].append(match)
    panels = {}
    paths = {}
    if args.public:
        paths = {name: args.public / name / "inputs.jsonl" for name in ("phase2", "language")}
    if args.transfer:
        paths["transfer"] = args.transfer
    for name, path in paths.items():
        panels[name] = panel(list(inputs(path)), parse, syntactic)
    times.sort()
    costs.update(
        documents=len(times),
        model_ms=round(sum(times), 3),
        p50_ms=round(times[ceil(0.50 * len(times)) - 1], 3),
        p95_ms=round(times[ceil(0.95 * len(times)) - 1], 3),
        probe_matching_ms={a: round(t, 3) for a, t in matching_ms.items()},
        wall_s=round(perf_counter() - start, 4),
        cpu_s=round(process_time(), 4),
        peak_kib=getrusage(RUSAGE_SELF).ru_maxrss,
    )
    print(json.dumps(dict(hits=hits, costs=costs, signatures=signatures, panels=panels, pipeline=nlp.pipe_names)))


def summarize(hits):
    hits["agreement"] = [a and b for a, b in zip(hits["order"], hits["expanded"], strict=True)]
    totals, strata, exact = {}, {}, {}
    for arm, values in hits.items():
        counts = Counter()
        families = defaultdict(Counter)
        outcomes = []
        pairs = zip(values[::2], values[1::2], strict=True)
        for row, (positive, foil) in zip(challenge(), pairs, strict=True):
            outcome = ("neither", "foil_only", "target_only", "both")[2 * positive + foil]
            counts[outcome] += 1
            families[row["family"]][outcome] += 1
            outcomes.append(outcome)
        totals[arm] = {"counts": counts, "by_family": families, "in_tsv_order": outcomes}
        strata[arm] = {key: val["target_only"] for key, val in families.items()}
        exact[arm] = {i for i, outcome in enumerate(outcomes, 1) if outcome == "target_only"}
    differences = {}
    for a, b in (("bag", "order"), ("order", "expanded"), ("direct", "expanded"), ("expanded", "agreement")):
        differences[a + "_to_" + b] = {"gains": sorted(exact[b] - exact[a]), "losses": sorted(exact[a] - exact[b])}
    rng = random.Random(513)
    delta = [n - strata["order"][k] for k, n in strata["expanded"].items()]
    draws = sorted(sum(rng.choices(delta, k=len(delta))) for _ in range(10_000))
    return {"arms": totals, "changes": differences, "bootstrap_delta_pairs_p025_p975": [draws[249], draws[9749]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--transfer", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--worker", choices=("parser", "lexical"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return worker(args)
    for line in (HERE / "freeze.sha256").read_text().splitlines():
        fingerprint, name = line.split()
        if sha256((HERE / name).read_bytes()).hexdigest() != fingerprint:
            raise ValueError(f"Study file differs from registration: {name}")
    versions = {k: version(k) for k in ("spacy", MODEL, "numpy", "thinc")}
    if versions["spacy"] != "3.8.11" or versions[MODEL] != "3.8.0":
        raise ValueError("Install spaCy 3.8.11 and en_core_web_sm 3.8.0 offline before running")
    packages = distribution(MODEL).files
    weights = {
        str(f): sha256(f.read_binary()).hexdigest() for f in packages
        if f.name in {"config.cfg", "model"} and f.parent.name not in {"ner", "senter"}
    }
    runs = {}
    for variant in ("lexical", "parser"):
        cmd = [sys.executable, "-B", "-I", str(Path(__file__).resolve()), *sys.argv[1:], "--worker", variant]
        runs[variant] = json.loads(subprocess.check_output(cmd))
    lex, dep = runs.values()
    for name, counts in lex["panels"].items():
        if counts["inputs_sha256"] != dep["panels"][name]["inputs_sha256"]:
            raise ValueError("Different inputs between workers")
        for scope in ("passages", "rows"):
            dep["panels"][name]["lexical_" + scope] = counts["surface_" + scope]
    report = {
        "packages": versions,
        "python": sys.version.split()[0],
        "weights_sha256": weights,
        "pipeline": {k: v["pipeline"] for k, v in runs.items()},
        "documents": len(lex["signatures"]),
        "token_or_lemma_drift": sum(x != y for x, y in zip(lex["signatures"], dep["signatures"], strict=True)),
        "selection": summarize(lex["hits"] | dep["hits"]),
        "coverage": dep["panels"],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in (("report", report), ("cost", {k: v["costs"] for k, v in runs.items()})):
        (args.out / f"{name}.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
