"""Verify the public nominal attribution development data with stdlib only."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

PIN = "f854625dd52f38e6198d8a2a9327b46a26dc50f5b6f59202183786d9c493e90a"
FIELDS = ["target", "name", "text", "label"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def order(row):
    return sha256(b"nominal-mixtures-v1\0" + row["name"].encode()).digest()


def main():
    data = Path(__file__).with_name("data.jsonl").read_bytes()
    check(sha256(data).hexdigest() == PIN, "Data digest has changed")
    raw = data.decode("utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    check(len(rows) == 160, "Wrong row count")
    check(
        raw == "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows),
        "Unexpected file encoding",
    )
    check(all(list(r) == FIELDS for r in rows), "Wrong fields")
    check(
        all(isinstance(v, str) and v and v == v.strip() and v.isprintable() for r in rows for v in r.values()),
        "Invalid value",
    )
    check(rows == sorted(rows, key=order), "Unexpected row order")
    for key in ("name", "text"):
        check(len({r[key].casefold() for r in rows}) == len(rows), f"Repeated {key}")
    counts = defaultdict(Counter)
    cues = defaultdict(Counter)
    for row in rows:
        name, target, text, label = (row[k] for k in ("name", "target", "text", "label"))
        check(target.endswith("s") and target.islower(), "Expected plural query term")
        check(not any(other["name"] in text for other in rows if other != row), "Cross-row name")
        counts[target][label] += 1
        cues[label].update(
            n=1,
            words=len(text.split()),
            title_in_prose=name in text,
            copula_start=text.startswith(name + " is a"),
            one_sentence=text.count(".") == 1,
            under_ten_words=len(text.split()) < 10,
        )
    check(len(counts) == 40, "Wrong number of targets")
    check(all(v == {"clear": 2, "unsafe": 2} for v in counts.values()), "Unexpected group balance")
    print(json.dumps({"targets": len(counts), "sha256": PIN, "surface_counts": cues}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
