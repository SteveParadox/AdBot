"""Rebuild the bundled action and participant index, without network access.

Use the unmodified Open English Wordnet 2026 JSON release. See the
accompanying NOTICE and LICENSE in backend/app/agent/lexicon.
"""
from collections import defaultdict
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

SHA256 = "126d271824ccfb57a991bbdfdf4d73b2662bda54b461a010b1aed83eb2a04597"
DEFAULT = Path(__file__).resolve().parents[1] / "backend/app/agent/lexicon/actions-v1.json"
WORD = re.compile("[a-z]{3,32}")
NEGATIVE = re.compile(r"\b(?:not|never|without|except|instead|preventing|avoiding|stopping|against)\b")
ACTION = ("noun.act.", "noun.communication.", "noun.process.", "noun.cognition.", "noun.event.")


def verb_forms(verb):
    yield verb + "ing"
    if verb.endswith("e"):
        yield verb[:-1] + "ing"
    if re.search("[aeiou][bcdfghjklmnpqrstvwxyz]$", verb):
        yield verb + verb[-1] + "ing"


def relations(sense, code):
    for key in sense.get("derivation", ()):
        word, _, tag = key.partition("%")
        if WORD.fullmatch(word) and tag.startswith(code):
            yield word


def index(archive):
    nouns, verbs, actions, synonyms = {}, {}, {}, {}
    for filename in sorted(archive.namelist()):
        label = filename.removeprefix("src/yaml/")
        if not filename.endswith(".json"):
            continue
        if label.startswith("entries-"):
            for word, entry in json.loads(archive.read(filename)).items():
                if not WORD.fullmatch(word):
                    continue
                if "n" in entry:
                    nouns[word] = entry["n"]["sense"][0]
                if "v" in entry:
                    verbs[word] = entry["v"]["sense"][0]
        elif label.startswith(ACTION):
            for key, record in json.loads(archive.read(filename)).items():
                actions[key] = record["definition"][0]
        elif label.startswith("verb."):
            for key, record in json.loads(archive.read(filename)).items():
                synonyms[key] = sorted(w for w in record["members"] if isinstance(w, str) and WORD.fullmatch(w))

    # A gloss can suggest which activity to check, never establish it.
    # Keep actions separate. Do not mix the participant of one with a
    # verb from another possible sense of the same word.
    forms = defaultdict(set)
    families = {}
    for verb, primary in verbs.items():
        for form in verb_forms(verb):
            forms[form].add(verb)
        group = synonyms.get(primary["synset"], [])
        people = sorted(set(relations(primary, "1:18:")))
        if group and people:
            families[verb] = [group, people]
    entries = {}
    for noun, primary in nouns.items():
        definition = actions.get(primary["synset"])
        if not definition:
            continue
        linked = set(relations(primary, "2:"))
        # Only consult prospective actions in the first positive definition.
        if not NEGATIVE.search(definition) and re.match(r"[a-z]+ing\b", definition):
            for word in re.findall(r"(?:^|\b(?:or|and) )([a-z]+ing)\b", definition.split(";")[0]):
                if len(forms.get(word, ())) == 1:
                    linked.update(forms[word])
        related = sorted(linked & families.keys())
        if related:
            entries[noun] = related
    used = {verb for related in entries.values() for verb in related}
    return {"source": SHA256, "actions": entries, "families": {v: families[v] for v in used}}


def build(source):
    with source.open("rb") as stream:
        if source.stat().st_size != 9392609 or hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Expected Open English Wordnet 2026 JSON archive")
        stream.seek(0)
        with ZipFile(stream) as archive:
            data = index(archive)
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = build(args.archive)
    if args.check:
        if args.out.read_bytes() != payload:
            raise ValueError("Bundled index differs from the verified build")
    else:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_bytes(payload)
    print(len(payload), hashlib.sha256(payload).hexdigest())
