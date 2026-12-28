"""Derive inanimate argument-frame ambiguity from the pinned English lexicon.

Only grammatical valency and lexical file classes. No sense, gloss,
synonyms, surface forms or examples are exported. The frame spelling
and meanings are defined in the upstream src/yaml/frames.yaml.
"""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

from .grammatical import SOURCE, REVISION
from .number import GRAMMAR
from .morphology import checked

ENTRIES = "50f07467d70dc1d01021f2319bc78c9189865606ed6700ac55f6ad0758340c8b"


def frame(senses):
    """Encode independent structural observations, including counterevidence."""
    features = 0
    for sense in senses:
        # Lexicographer file codes. Use the English argument frames, which
        # vary by sense, rather than assuming every subject is animate.
        file = sense["id"].split("%")[1].split(":")[1]
        frames = set(sense.get("subcat", ()))
        if "vtii" in frames:
            features |= 1
            if file == "35":  # contact
                features |= 2
            if file == "31" and "via-that" in frames:  # propositional cognition
                features |= 4
            if file == "42":  # stative
                features |= 8
        if file == "32" and "via-that" in frames:  # declarative communication
            features |= 16
        if file == "31" and "vtai" in frames:  # cognitive with animate subject
            features |= 32
        if "vii" in frames:
            features |= 256 if file == "42" else 512
        if file == "30" and "vtii" in frames:
            features |= 1024
        if "vii-pp" in frames:
            features |= 2048
        if sense.get("antonym"):
            features |= 64
        if file == "41" or file == "30" and frames.intersection({"vtia", "vtaa"}):
            features |= 128
    return features


def build(folder, index):
    import yaml

    source = json.loads(checked(index, GRAMMAR))
    digest = sha256()
    observed = {}
    for path in sorted((folder / "src/yaml").glob("entries-*.yaml")):
        raw = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + raw)
        for lemma, entry in yaml.load(raw, Loader=yaml.CSafeLoader).items():
            flags = frame(entry.get("v", {}).get("sense", ()))
            for sense in entry.get("n", {}).get("sense", ()):
                file = sense["id"].split("%")[1].split(":")[1]
                # Possible argument types. In particular an object of
                # communication can challenge a whole assertion.
                flags |= {"06": 4096, "07": 8192, "10": 16384}.get(file, 0)
            if flags:
                observed[lemma] = flags
    if digest.hexdigest() != ENTRIES:
        raise ValueError("Unknown frame input")
    parsed = [observed.get(r.split(":")[0], 0) for r in source["readings"]]
    flags = b"".join(f.to_bytes(2, "little") for f in parsed)
    meta = {k: v for k, v in source.items() if k not in {"readings", "changes"}}
    assert meta["sha256"] == SOURCE and meta["revision"] == REVISION
    from base64 import b64encode

    result = dict(
        **meta,
        index=GRAMMAR,
        entries=ENTRIES,
        changes=(
            "Two bytes (little endian) per lemma in grammatical.json order. Bits 1,2,4,8 are "
            "inanimate transitive, contact, cognitive with clause complement "
            "and stative uses respectively. Bit 16 communication with clause, "
            "32 animate subject cognition, 64 antonymy, 128 animate patient change "
            "or social action. Inanimate subject with 256 stative or 512 non-stative "
            "intransitive, 1024 transitive change, 2048 prepositional complement. "
            "Noun readings 4096 physical artifact, 8192 attribute, 16384 communication. "
            "Union across senses. "
            "No word-sense disambiguation or evidence of an individual relationship."
        ),
        frames=b64encode(flags).decode("ascii"),
    )
    print(len(observed), Counter(parsed))
    return (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("index", type=Path)
    cli.add_argument("out", type=Path)
    a = cli.parse_args()
    data = build(a.folder, a.index)
    a.out.write_bytes(data)
    print(sha256(data).hexdigest(), len(data))
