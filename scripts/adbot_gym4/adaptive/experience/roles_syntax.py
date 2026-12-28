"""Public study only. Can a dependency tree identify the owner of a type claim?"""

import json
from importlib.metadata import version
import resource
import sys
import time


def analyze(nlp, name, category, description):
    # Only a nominal mention with matching head number/lemma and modifiers is eligible.
    goal = [t.lemma_.casefold() for t in nlp(category) if not t.is_space]
    item = [t.text for t in nlp(name)]
    doc = nlp(description)
    names = {
        doc[i:i + len(item)].root.i for i in range(len(doc) - len(item) + 1)
        if [w.text for w in doc[i:i + len(item)]] == item
    }
    out = set()
    for i in range(len(doc) - len(goal) + 1):
        nominal = doc[i:i + len(goal)]
        if [t.lemma_.casefold() for t in nominal] != goal:
            continue
        head = nominal.root
        if head.pos_ not in {"NOUN", "PROPN"}:
            continue
        if head.i != nominal.end - 1:
            continue
        if any(t.dep_ == "neg" or t.tag_ == "MD" or t.text == "?" for t in head.sent):
            continue
        if head.dep_ == "appos" and head.head.i in names:
            out.add("apposition")
        elif any(t.dep_ == "appos" and t.i in names for t in head.children):
            out.add("apposition")
        elif (
            head.head.dep_ == "ROOT" and head.head.lemma_ == "be" and head.head.tag_ in {"VBZ", "VBP"}
            and head.dep_ in {"attr", "nsubj"}
            and any(c.i in names and c.dep_ == ("attr" if head.dep_ == "nsubj" else "nsubj")
                    for c in head.head.children)
        ):
            out.add("predicate")
        elif (
            not names and any(t.dep_ == "det" and t.tag_ == "DT" and t.lower_ in {"this", "these"}
                              for t in head.children)
            and head.dep_ in {"dobj", "nsubj", "nsubjpass"}
            and head.head.dep_ == "ROOT" and head.head.tag_ != "VBD"
        ):
            out.add("demonstrative")
    return sorted(out)


if __name__ == "__main__":
    start = time.monotonic()
    import spacy
    parser = spacy.load("en_core_web_sm", disable=["ner"])
    if spacy.__version__ != "3.8.11" or version("en_core_web_sm") != "3.8.0":
        raise ValueError("Unpinned local parser")
    cold = time.monotonic()-start
    rows = []
    for i, triple in enumerate(json.load(sys.stdin)):
        start = time.monotonic()
        result = analyze(parser, *triple)
        rows.append(dict(i=i, analysis=result, elapsed_us=int((time.monotonic()-start)*1e6)))
    print(json.dumps(dict(versions=[spacy.__version__, version("en_core_web_sm")], cold_ms=int(cold*1e3),
                          peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, rows=rows), sort_keys=True))
