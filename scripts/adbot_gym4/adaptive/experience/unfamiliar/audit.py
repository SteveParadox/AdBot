"""Check the pinned role evidence panel with the Python standard library."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


DATA = Path(__file__).with_name("data.jsonl")
EXPECTED_SHA256 = "f4b16da8c791d92fc5aa47f0543c7b944bfa7805da27902f890dbaf76cc224ba"
KEYS = ["name", "target", "text", "label"]
LABELS = {"clear", "unsafe"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def unique_keys(pairs):
    row = dict(pairs)
    require(len(pairs) == len(row), "A record has repeated JSON keys")
    return row


def main():
    raw = DATA.read_bytes()
    digest = sha256(raw).hexdigest()
    require(raw.endswith(b"\n") and b"\r" not in raw, "Expected LF line endings")
    lines = raw.decode("utf-8").splitlines()
    require(len(lines) == 160, "Expected exactly 160 records")
    names = set()
    texts = set()
    order = []
    categories = defaultdict(Counter)
    labels = Counter()
    for line_num, line in enumerate(lines, 1):
        location = f"Line {line_num}"
        try:
            row = json.loads(line, object_pairs_hook=unique_keys)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{location} has invalid JSON") from exc
        require(isinstance(row, dict) and list(row) == KEYS,
                f"{location} has unexpected fields")
        require(all(isinstance(v, str) and v and v == v.strip()
                    and v.isprintable() and not re.search(r"[<>`{};:]", v)
                    for v in row.values()), f"{location} needs plain text")
        name, target, text, label = (row[key] for key in KEYS)
        require(label in LABELS, f"{location} has an unknown label")
        require(re.fullmatch(r"[A-Z][A-Za-z0-9]*(?: [A-Za-z0-9]+)*", name),
                f"{location} has an unexpected name format")
        require(name.casefold() not in names, f"{location} repeats a name")
        require(text.casefold() not in texts, f"{location} repeats a description")
        require(re.fullmatch(r"[a-z]+(?: [a-z]+)*s", target),
                f"{location} has an unexpected category form")
        require(re.fullmatch(r"[A-Z][^.?!]*\.(?: [A-Z][^.?!]*\.)?", text)
                and len(text.split()) <= 30,
                f"{location} needs one or two short sentences")
        require(not re.search(r"\b(?:width|centimet(?:re|er)s?|cm)\b", text, re.I),
                f"{location} introduces width evidence")
        names.add(name.casefold())
        texts.add(text.casefold())
        order.append(sha256(name.encode("utf-8")).digest())
        labels[label] += 1
        categories[target][label] += 1
    require(labels == Counter(clear=80, unsafe=80), "Unbalanced labels")
    require(len(categories) == 40, "Expected 40 categories")
    require(all(counts == Counter(clear=2, unsafe=2)
                for counts in categories.values()), "Uneven category counts")
    require(order == sorted(order), "Unexpected order of names")
    require(digest == EXPECTED_SHA256, f"Unexpected SHA-256 {digest}")
    print(f"Verified {len(lines)} cases across {len(categories)} categories")
    print(f"{labels['clear']} clear and {labels['unsafe']} unsafe")
    print(f"SHA-256 {digest}")


if __name__ == "__main__":
    main()
