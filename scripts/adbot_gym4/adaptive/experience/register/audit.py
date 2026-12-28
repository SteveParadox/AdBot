"""Check the public panel, without displaying individual descriptions."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import statistics


SHA256 = "e6dc4ee9af3504a754e4af4d08a6930890cfd79e505a7028da620c0e1986193b"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def trigrams(row):
    text = row["text"].replace(row["name"], "ITEM").casefold()
    words = re.findall("[a-z]+", text)
    return set(zip(words, words[1:], words[2:]))


def audit(data):
    check(sha256(data).hexdigest() == SHA256, "Unexpected bytes")
    rows = list(map(json.loads, data.decode("utf-8").splitlines()))
    check(len(rows) == 128, "Unexpected size")
    check(
        all(
            isinstance(r, dict)
            and set(r) == {"name", "target", "text", "label"}
            and all(isinstance(v, str) and v and v.strip() == v and v.isprintable() for v in r.values())
            for r in rows
        ),
        "Invalid row form",
    )
    names = {row["name"].casefold() for row in rows}
    descriptions = {row["text"].replace(row["name"], "ITEM").casefold() for row in rows}
    check(len(names) == len(descriptions) == len(rows), "Duplicate name or description")
    order = [sha256(b"caliper-v1\0" + row["name"].encode("utf-8")).digest() for row in rows]
    check(order == sorted(order), "Unexpected order")
    groups = defaultdict(Counter)
    summaries = defaultdict(list)
    for row in rows:
        groups[row["target"]][row["label"]] += 1
        summaries[row["label"]].append(row)
        text = row["text"]
        check(row["name"] in text, "Missing name")
        check(7 <= len(text.split()) <= 50, "Review description length")
        check(not re.search(r"@|://|\d|www\.", text), "Review numeric or contact data")
    check(len(groups) == 32, "Unexpected number of targets")
    check(all(counts == Counter(clear=2, unsafe=2) for counts in groups.values()), "Imbalanced target")
    sets = list(map(trigrams, rows))
    overlap = max(len(a & b) / len(a | b) for a, b in combinations(sets, 2))
    return {
        "sha256": SHA256,
        "unique_names": len(names),
        "unique_masked_descriptions": len(descriptions),
        "targets": len(groups),
        "max_masked_trigram_jaccard": round(overlap, 4),
        "diagnostics": {
            label: {
                "rows": len(group),
                "opens_with_name": sum(row["text"].startswith(row["name"]) for row in group),
                "contains_width": sum("width" in row["text"].lower() for row in group),
                "mean_words": round(statistics.mean(len(row["text"].split()) for row in group), 2),
                "sentence_counts": dict(Counter(1 + row["text"].count(". ") for row in group)),
            }
            for label, group in sorted(summaries.items())
        },
    }


if __name__ == "__main__":
    print(json.dumps(audit(Path(__file__).with_name("data.jsonl").read_bytes()), sort_keys=True))
