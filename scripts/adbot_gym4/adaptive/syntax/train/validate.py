"""Check the scope corpus using only Python's standard library."""
from collections import Counter
from pathlib import Path
import re
import unicodedata


SPAN = re.compile(r"\[([QTRFP]):([^\[\]]+)\]")


def check():
    source = Path(__file__).with_name("requests.txt").read_bytes().decode("utf-8")
    if not source.endswith("\n") or source.startswith("\ufeff"):
        raise ValueError("Expected a final newline and no byte order mark")
    rows = source[:-1].split("\n")
    if len(rows) < 300:
        raise ValueError("Expected at least 300 objectives")
    seen = {}
    spans = Counter()
    coverage = Counter()
    structures = set()
    for number, row in enumerate(rows, 1):
        def fail(message):
            raise ValueError(f"Line {number} — {message}")

        if not row or row != row.strip() or "  " in row or not row.isprintable():
            fail("Blank line, extraneous whitespace, or nonprinting character")
        outside = SPAN.sub("", row)
        if "[" in outside or "]" in outside:
            fail("Malformed, empty, nested, or unknown label")
        tags = []
        for match in SPAN.finditer(row):
            tag, phrase = match.groups()
            if phrase != phrase.strip() or not any(c.isalnum() for c in phrase):
                fail("Empty phrase or whitespace at a phrase boundary")
            if phrase[0] in ".,:;!?" or phrase[-1] in ".,:;!?":
                fail("Delimiter inside span")
            if match.start() and row[match.start()-1].isalnum():
                fail("Span starts inside a word")
            if match.end() < len(row) and row[match.end()].isalnum():
                fail("Span ends inside a word")
            tags.append(tag)
        if tags.count("T") != 1:
            fail("Expected exactly one target")
        plain = unicodedata.normalize("NFKC", SPAN.sub(r"\2", row)).casefold()
        key = tuple(re.findall(r"\w+", plain))
        if key in seen:
            fail(f"Duplicate of line {seen[key]} after punctuation normalization")
        seen[key] = number
        spans.update(tags)
        coverage.update(set(tags))
        structures.add("".join(tags))
    print(f"{len(rows)} unique requests, {sum(spans.values())} spans, "
          f"{len(structures)} distinct label sequences")
    for tag in "QTRFP":
        print(f"{tag}  {spans[tag]} spans in {coverage[tag]} requests")


if __name__ == "__main__":
    check()
