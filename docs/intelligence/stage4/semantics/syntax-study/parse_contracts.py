"""Project an asserted type plus the complete supporting sentence from observed prose."""

import re
import json
import sys
import resource
import time
import spacy

# Structural roles. No category words or semantic expansions.
SUPPLY = {
    "offer",
    "sell",
    "provide",
    "deliver",
    "supply",
    "rent",
    "lease",
    "include",
    "feature",
}
UNCERTAIN = re.compile(
    r"\b(?:only|used to|previously|before|originally|once|now|planning|proposed|planned|eventually|former(?:ly)?|if|without|no(?:t| longer)?|never|future|soon|expect|might|can(?:not|'t)|may|could|would|should|unless|except|stop(?:ped)?|discontinue[ds]?)\b|\?",
    re.I,
)


def safe_alias(token, name):
    return (
        token.lemma_.casefold() in {"we", "i", "this", "they", "it", "he", "she"}
        or token.text.casefold() in name.casefold().split()
    )


def subject_of(root, name):
    return any(safe_alias(t, name) for t in root.children if t.dep_ == "nsubj")


def select(doc, name):
    candidates = []
    for sentence in doc.sents:
        root = sentence.root
        if (
            UNCERTAIN.search(sentence.text)
            or any(t.dep_ == "neg" for t in sentence)
            or len(sentence.text) > 400
        ):
            continue
        nominal = None
        role = ""
        if root.pos_ in {"NOUN", "PROPN"}:
            nominal = root
            role = "nominal"
        if root.lemma_ == "be" and subject_of(root, name):
            nominal = next((t for t in root.children if t.dep_ == "attr"), None)
            role = "identity"
        if root.lemma_ in SUPPLY and subject_of(root, name):
            nominal = next((t for t in root.children if t.dep_ == "dobj"), None)
            role = "offer"
        if nominal is None or nominal.pos_ not in {"NOUN", "PROPN"}:
            continue
        np = next((np for np in sentence.noun_chunks if np.root == nominal), None)
        if not np or len(np) > 16:
            continue
        # Keep noun compounds and modifiers. Never concatenate disjoint pieces.
        # Do not promote an embedded prepositional object to the offering.
        start = np.start
        if np[0].dep_ in {"det", "poss"}:
            start += 1
        if start >= np.end:
            continue
        core = doc[start : np.end].text.strip()
        if len(core) < 3:
            continue
        candidates.append(
            dict(
                role=role,
                np=core,
                assertion=sentence.text.strip(),
                head=nominal.lemma_.casefold(),
                multi=any(t.dep_ == "conj" for t in nominal.children),
            )
        )
    if not candidates:
        return {}
    c = next((x for x in candidates if x["role"] == "identity"), candidates[0])
    return {**c, "distinct": len({x["np"].casefold() for x in candidates})}


if __name__ == "__main__":
    start = time.monotonic()
    base = time.process_time()
    nlp = spacy.load("en_core_web_sm", exclude=["ner"])
    loading = time.monotonic() - start
    examples = [json.loads(line) for line in sys.stdin]
    for item, doc in zip(
        examples,
        nlp.pipe([x.get("description", "") for x in examples], batch_size=48),
        strict=True,
    ):
        print(
            json.dumps(
                {"id": item["id"], **select(doc, item.get("name", ""))},
                ensure_ascii=False,
            )
        )
    print(
        json.dumps(
            dict(
                n=len(examples),
                cpu=time.process_time() - base,
                wall=time.monotonic() - start,
                load=loading,
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                model=nlp.meta["version"],
                spacy=spacy.__version__,
            )
        ),
        file=sys.stderr,
    )
