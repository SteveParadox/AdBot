"""Check the released JSONL using only the Python standard library."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

EXPECTED_SHA256 = "d2d827604219f6d4814ca2333d392fb8e525f6ea11839ce459a9ceedd4e38248"
FIELDS = {"target", "name", "text", "label", "group"}


def distinct_keys(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def audit(data):
    rows = []
    names, texts = set(), set()
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        row = json.loads(line, object_pairs_hook=distinct_keys)
        if not isinstance(row, dict) or row.keys() != FIELDS:
            raise ValueError(f"line {number} has the wrong fields")
        if any(not isinstance(v, str) or not v.strip() or v.strip() != v for v in row.values()):
            raise ValueError(f"line {number} has an invalid value")
        if not re.fullmatch(r"[A-Z][a-z]{1,8} [A-Z][a-z]{1,8}", row["name"]):
            raise ValueError(f"line {number} has an invalid name")
        if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", row["group"]):
            raise ValueError(f"line {number} has an invalid group")
        if row["text"][-1] not in ".?!" or any(c.isdigit() for c in row["text"]):
            raise ValueError(f"line {number} has an invalid description")
        name, text = row["name"].casefold(), row["text"].casefold()
        if name in names or text in texts:
            raise ValueError(f"line {number} repeats a name or description")
        names.add(name)
        texts.add(text)
        rows.append(row)

    for field, count, per_label in (("target", 24, 2), ("group", 12, 4)):
        values = {row[field] for row in rows}
        if len(values) != count:
            raise ValueError(f"unexpected number of {field} values")
        for value in values:
            subset = [r for r in rows if r[field] == value]
            labels = Counter(r["label"] for r in subset)
            if labels != {"clear": per_label, "unsafe": per_label}:
                raise ValueError(f"incorrect label counts within a {field}")
            mentions = Counter(r["label"] for r in subset if r["name"] in r["text"])
            if mentions["clear"] != mentions["unsafe"]:
                raise ValueError(f"name mentions unbalanced within a {field}")

    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("the data differ from the release fingerprint")
    return len(rows), digest


if __name__ == "__main__":
    try:
        total, fingerprint = audit(Path(__file__).with_name("data.jsonl").read_bytes())
    except (ValueError, OSError) as error:
        raise SystemExit(f"FAIL {error}") from None
    print(f"PASS {total} rows SHA-256 {fingerprint}")
