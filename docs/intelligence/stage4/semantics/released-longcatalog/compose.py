"""Rebuild and independently validate the private development panel. Python 3.9+."""
import argparse
import collections
import hashlib
import itertools
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROSE = HERE / "cards.txt"
DATA = "development.json"
KEYS = "development.annotations.json"
MANIFEST = "development.manifest.json"
ASSETS = ("PROTOCOL.md", "cards.txt", "compose.py", "grade.py", "project.py", "exercise.py")
STRATA = {
    "match": {"d": "direct", "p": "paraphrase", "c": "unrelated_caveat", "r": "corrected_positive"},
    "nonmatch": {"n": "different_offering", "x": "excluded", "t": "third_party",
                 "g": "generic_control", "i": "incompatible_condition", "e": "corrected_negative",
                 "a": "adjacent_offering", "h": "retired", "f": "future_only"},
    "unknown": {"u": "unspecified", "s": "missing_condition", "q": "pending", "k": "conflict"},
}
CODES = {k: (truth, label) for truth, labels in STRATA.items() for k, label in labels.items()}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(*parts):
    # The key to the ordering never depends on an answer or annotation.
    return hashlib.blake2b("\0".join(parts).encode(), digest_size=16, person=b"long-catalog-v1").hexdigest()


def trigrams(text):
    words = re.findall("[a-z0-9]+", text.casefold())
    return set(zip(words, words[1:], words[2:]))


def records():
    domain = exact = None
    objectives = []
    seen_domains = set()
    for line in PROSE.read_text(encoding="utf-8").splitlines():
        check(line and line.strip() == line, "blank line or excess whitespace")
        if line.startswith("@"):
            domain, exact, objectives = line[1:], None, []
            check(domain and domain not in seen_domains, "repeated domain")
            seen_domains.add(domain)
        elif line.startswith("?"):
            subject, objective = line[1:].split("|")
            check(subject and objective.count(subject) == 1, "invalid subject span")
            objectives.append((subject, objective))
        elif line.startswith("^"):
            check(not exact and line[1:], "invalid metadata request")
            exact = line[1:]
        else:
            check(domain and len(objectives) == 2, "expected two tasks")
            codes, name, label, tag_string, description, note = line.split("|")
            codes = codes.split()
            check(len(codes) == 2 and all(c in CODES for c in codes), "invalid adjudication")
            check(all(x.strip() == x and x for x in (name, label, tag_string, description, note)), "invalid field")
            check(140 <= len(description) <= 430, "length out of bounds")
            check(len(re.findall(r"[.?!](?: |$)", description)) >= 3, "too few sentences")
            check((label != "-") == (tag_string != "-") == bool(exact), "incomplete metadata")
            item = {"name": name, "description": description}
            if exact:
                tags = tag_string.split(",")
                check(len(tags) == len(set(tags)) and all(t and t.strip() == t for t in tags), "invalid tags")
                item.update(label=label, tags=tags)
            yield domain, objectives, exact, item, codes, note


def assemble():
    names = set()
    grams = []
    cases = []
    notes = {}
    scores = collections.defaultdict(collections.Counter)
    metadata_cross = collections.Counter()
    counts = collections.Counter()
    for domain, objectives, exact, item, codes, note in records():
        name = item["name"]
        check(name.casefold() not in names, "duplicate name")
        names.add(name.casefold())
        grams.append(trigrams(item["description"]))
        counts[domain] += 1
        catalog = identity("catalog", domain)

        def add(mode, subject, objective, truth, stratum, reason):
            key = identity("row", mode, objective, name)
            check(key not in notes, "duplicate assessment")
            case = {"id": key, "domain": domain, "operation": mode, "objective": objective,
                    "subject": subject, **item, "truth": truth}
            if mode != "semantic":
                case["requested_label"] = subject
            cases.append(case)
            notes[key] = {"catalog": catalog, "task": identity("task", mode, objective),
                          "mode": mode, "stratum": stratum, "reason": reason}
            scores[(mode, objective)][truth] += 1

        for (subject, objective), code in zip(objectives, codes):
            truth, stratum = CODES[code]
            add("semantic", subject, objective, truth, stratum, note)
        if exact:
            label = item["label"] == exact
            tag = exact in item["tags"]
            metadata_cross[(label, tag)] += 1
            for mode, field, found in (("exact_label", "label", label), ("exact_tag", "tag", tag)):
                obj = f"Show entries with the {field} exactly equal to '{exact}'."
                add(mode, exact, obj, "match" if found else "nonmatch", mode,
                    f"Requested {field} " + ("present." if found else "absent."))

    check(len(names) == 195 and len(counts) == 13 and set(counts.values()) == {15}, "catalog size changed")
    check(len(cases) == 510 and len(scores) == 34, "objective count changed")
    check(len(metadata_cross) == 4, "missing metadata contrast")
    for (mode, objective), freq in scores.items():
        check(freq["match"] and freq["nonmatch"] and sum(freq.values()) == 15, "missing class or task rows")
        check(bool(freq["unknown"]) == (mode == "semantic"), "unknown coverage changed")
    check(len({tuple(sorted(g)) for g in grams}) == len(grams), "duplicate prose")
    maximum = max(len(a & b) / len(a | b) for a, b in itertools.combinations(grams, 2))
    check(maximum < .30, "possible near-duplicate")
    cases.sort(key=lambda c: c["id"])
    notes = {k: notes[k] for k in sorted(notes)}
    return cases, notes


def artifacts():
    cases, notes = assemble()
    encoded = {DATA: encode(cases), KEYS: encode(notes)}
    manifest = {f: digest((HERE / f).read_bytes()) for f in ASSETS}
    manifest.update({k: digest(v) for k, v in encoded.items()})
    encoded[MANIFEST] = encode(manifest)
    return encoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true", help="create the three derived files only if absent")
    args = parser.parse_args()
    outputs = artifacts()
    if args.freeze:
        check(not any((HERE / f).exists() for f in outputs), "an output already exists")
        for f, raw in outputs.items():
            with (HERE / f).open("xb") as stream:
                stream.write(raw)
    for f, raw in outputs.items():
        check((HERE / f).read_bytes() == raw, "freeze changed")
    print("manifest_sha256", digest(outputs[MANIFEST]))


if __name__ == "__main__":
    main()
