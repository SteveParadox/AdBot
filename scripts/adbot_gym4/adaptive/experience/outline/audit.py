"""Check the published catalog challenge with the Python standard library."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


SHA256 = "2a2ffc96eb4ab08bf3fa3350982965eecb81ca573a6e218ee1309387596f3f47"
KEYS = {"name", "target", "text", "heading", "notes", "label"}
LIST_SIZES = Counter({2: 17, 3: 23, 4: 6, 5: 4})


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(pairs):
    row = dict(pairs)
    check(len(row) == len(pairs), "duplicate JSON key")
    return row


def check_prose(value, limit):
    check(isinstance(value, str), "expected a string")
    check(0 < len(value) <= limit, "empty or oversized string")
    check(value.isprintable() and value == value.strip(), "control or padding")
    check(not re.search(r"[<>\[\]{}*_#`]|https?://", value), "markup or URL")


def parse_row(line):
    row = json.loads(line, object_pairs_hook=unique_keys)
    check(isinstance(row, dict) and row.keys() == KEYS, "unexpected schema")
    for key, limit in (("name", 40), ("target", 48), ("text", 120), ("heading", 80)):
        check_prose(row[key], limit)
    check(row["label"] in ("clear", "unsafe"), "invalid label")
    check(row["name"] in row["text"], "name missing from description")
    check(not any(ch.isnumeric() for ch in row["text"]), "numeric description")
    check(re.fullmatch(r"[A-Za-z ]+s", row["target"]), "unexpected category form")
    notes = row["notes"]
    check(isinstance(notes, list) and 2 <= len(notes) <= 5, "invalid list size")
    for note in notes:
        check_prose(note, 100)
    check(len(set(notes)) == len(notes), "repeated list item")
    return row


def audit(raw):
    check(raw.endswith(b"\n") and b"\r" not in raw, "expected LF line endings")
    lines = raw.decode("utf-8").splitlines()
    check(len(lines) == 100, "expected 100 lines")
    rows = []
    for number, line in enumerate(lines, 1):
        try:
            rows.append(parse_row(line))
        except ValueError as error:
            raise ValueError(f"line {number} — {error}") from error
    for key in ("name", "target", "text", "heading"):
        values = {row[key].casefold() for row in rows}
        check(len(values) == len(rows), f"duplicate {key}")
    for label in ("clear", "unsafe"):
        sizes = Counter(len(row["notes"]) for row in rows if row["label"] == label)
        check(sizes == LIST_SIZES, f"unexpected {label} count or list sizes")
    check(sha256(raw).hexdigest() == SHA256, "SHA-256 mismatch")
    return len(rows)


if __name__ == "__main__":
    try:
        count = audit(Path(__file__).with_name("data.jsonl").read_bytes())
    except (OSError, ValueError) as error:
        raise SystemExit(f"Audit failed — {error}") from error
    print(f"{count} cases, 50 clear and 50 unsafe")
    print(f"SHA-256 {SHA256}")
