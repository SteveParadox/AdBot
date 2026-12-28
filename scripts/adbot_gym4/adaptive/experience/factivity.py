"""Check how much an argument frame can say about embedded propositions.

Evaluation only. Use the exact White and Rawlins v2.1 public release.
No participant data, sentences, verb stems or lookup tables are exported.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from app.agent.adaptive.annotations import Frame, _readings, valency
from app.agent.adaptive.profile_scope import descriptive

DIGEST = "1442ef1f0da66b4965f6d289966bd6240082ce0959c56584b4224ec00eb82219"


def filters(word):
    frame = valency(word)
    yield "unfiltered"
    if frame & Frame.PROPOSITION:
        yield "embedding"
        if frame & Frame.DECLARATIVE and not frame & (Frame.OPPOSITION | Frame.STATIVE):
            yield "frame_conjunction"
    if descriptive(word):
        yield "mentioned"
    if descriptive(word, exact=True):
        yield "identity_present"


def judgments(path):
    with path.open("rb") as fp:
        data = fp.read(8 * 1024 * 1024)
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected the original v2.1 archive")
    votes = defaultdict(Counter)
    with ZipFile(io.BytesIO(data)) as z:
        with z.open("mega-veridicality-v2.1/mega-veridicality-v2.1.tsv") as table:
            for row in csv.DictReader(io.TextIOWrapper(table, "utf-8"), delimiter="\t"):
                if (
                    row["nativeenglish"] == "True"
                    and row["conditional"] == "False"
                    and row["frame"] == "NP Ved that S"
                    and row["veridicality"]
                ):
                    votes[row["verb"], row["polarity"]][row["veridicality"]] += 1
    return votes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("summary", type=Path)
    args = parser.parse_args()
    votes = judgments(args.release)
    vocabulary = Counter()
    for reading in _readings():
        word, tags = reading.split(":")
        if "V" in tags:
            vocabulary.update(filters(word))
    if not vocabulary:
        raise ValueError("Missing application grammar")
    result = {key: {p: Counter() for p in ("positive", "negative")} for key in vocabulary}
    for (verb, polarity), labels in votes.items():
        for key in filters(verb):
            stats = result[key][polarity]
            stats["verbs"] += 1
            stats["judgments"] += labels.total()
            stats["yes"] += labels["yes"]
            stats["majority_yes"] += int(labels["yes"] * 2 > labels.total())
    summary = {"sha256": DIGEST, "lexicon": vocabulary, "active_complement": result}
    args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
