"""Measure two scope ambiguities over the full pinned English ontology.

Changing composition is not in general identity preserving. In particular
a modifying substance can describe the material of a created object or
turn a natural kind into a representation. Separately, an adjective's
defining contrast can withdraw an entire assertion. Encode only possible
objections. There are no class pairs, semantic equivalents, sense maps,
task examples or sites in the result.
"""

from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re

from .grammatical import SOURCE, REVISION
from .number import GRAMMAR
from .morphology import checked


def build(folder: Path, index: Path):
    import yaml
    from app.agent.adaptive.language import NEGATIVE

    original = json.loads(checked(index, GRAMMAR))
    folder = folder / "src/yaml"
    entries = {}
    digest = sha256()
    for path in sorted(folder.glob("*.yaml")):
        if path.name.startswith(("noun.", "verb.", "adj.", "adv.")):
            content = path.read_bytes()
            digest.update(path.name.encode() + b"\x00" + content)
            if path.name.startswith(("noun.", "adj.")):
                entries.update(yaml.load(content, Loader=yaml.CSafeLoader))
    if digest.hexdigest() != SOURCE:
        raise ValueError("Unrecognized lexical input")

    @lru_cache(maxsize=None)
    def physical(sense):
        # Upper ontological distinction between something made and
        # something physical of unspecified origin. Abstract readings
        # do not help resolve the composition relation.
        if sense == "00022119-n":
            return 2
        if sense == "00001930-n":
            return 1
        parents = entries[sense].get("hypernym", []) + entries[sense].get(
            "instance_hypernym", []
        )
        return max((physical(p) for p in parents), default=0)

    @lru_cache(maxsize=None)
    def collective(sense):
        # A collective noun can denote an aggregate or a set. A
        # deictic restriction can then refer back to an observed
        # grouping. No members or names of groups are retained.
        row = entries[sense]
        return sense == "00031563-n" or any(
            collective(p) for p in row.get("hypernym", ())
        )

    @lru_cache(maxsize=None)
    def challenged(sense):
        gloss = " ".join(entries[sense]["definition"]).casefold()
        return not NEGATIVE.isdisjoint(re.findall("[a-z]+", gloss))

    counts = defaultdict(Counter)
    for key, entry in entries.items():
        for word in entry["members"]:
            if entry["partOfSpeech"] == "n":
                counts[word][physical(key)] += 1
                counts[word]["collective"] += collective(key)
            else:
                counts[word]["modifier"] += 1
                if challenged(key) or any(
                    challenged(x) for x in entry.get("similar", ())
                ):
                    counts[word]["weak"] += 1

    def uncertain(row):
        # Ambiguous physical origin, including an adjective in a tie,
        # precludes silently removing a composition modifier.
        mixed = row[2] == 0 or row[1] > row[2] or (row[1] == row[2] and row["modifier"])
        weak = row["modifier"] and 2 * row["weak"] >= row["modifier"]
        return str(
            int(bool(mixed)) + 2 * int(bool(weak)) + 4 * int(not row["collective"])
        )

    keys = [r.split(":")[0] for r in original["readings"]]
    flags = "".join(uncertain(counts[key]) for key in keys)
    meta = {k: v for k, v in original.items() if k not in {"readings", "changes"}}
    assert meta["sha256"] == SOURCE and meta["revision"] == REVISION
    out = dict(
        **meta,
        index=GRAMMAR,
        changes=(
            "In grammatical.json lemma order. Bit 1 unresolved origin of a physical noun. "
            "Bit 2 at least half of adjective readings have direct or adjacent gloss negation. "
            "Bit 4 no collective noun reading. No flag establishes a fact."
        ),
        flags=flags,
    )
    print(Counter(flags))
    return (json.dumps(out, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "ascii"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    content = build(args.folder, args.index)
    args.output.write_bytes(content)
    print(sha256(content).hexdigest(), len(content))
