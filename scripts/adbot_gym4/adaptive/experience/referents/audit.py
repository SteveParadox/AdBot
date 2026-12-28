"""Private local checks. Keep this scratch script out of the public release."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from unicodedata import normalize

ROOT = Path(__file__).resolve().parent
PANEL = ROOT / "data.jsonl"
EXPECTED = "695f39aa611176ad8228de06ea201b015b8bd7a66392f3d7c426f7d513321fee"
FIELDS = {"name", "target", "text", "label"}
NUMERALS = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|"
    r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|half|"
    r"dozen|twice|thrice)\b", re.IGNORECASE,
)
MEASURES = re.compile(r"\b(?:width|wide|cm|mm|inches|centimet(?:er|re)s?)\b", re.I)


def unique_fields(pairs):
    assert len(dict(pairs)) == len(pairs)
    return dict(pairs)


def key(value):
    return " ".join(re.findall(r"\w+", normalize("NFKC", value).casefold()))


def verify():
    raw = PANEL.read_bytes()
    assert raw.endswith(b"\n") and b"\r" not in raw
    records = [json.loads(line, object_pairs_hook=unique_fields)
               for line in raw.decode("utf-8").splitlines()]
    assert len(records) == 120
    counts = defaultdict(Counter)
    names = set()
    descriptions = set()
    implicit = Counter()
    for line_no, record in enumerate(records, 1):
        assert record.keys() == FIELDS, line_no
        for value in record.values():
            assert isinstance(value, str) and value and value == value.strip(), line_no
            assert value.isprintable() and not any(c.isnumeric() for c in value), line_no
            assert not NUMERALS.search(value), (line_no, value)
            assert not re.search(r"[:;]", value), line_no
        name, target = record["name"], record["target"]
        text, label = record["text"], record["label"]
        assert re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)*", name), name
        assert re.fullmatch(r"[a-z]+(?: [a-z]+)*s", target), target
        assert label in {"clear", "unsafe"}, line_no
        assert not MEASURES.search(text), line_no
        assert key(name) not in names and key(text) not in descriptions, line_no
        names.add(key(name))
        descriptions.add(key(text))
        counts[target][label] += 1
        if name not in text:
            implicit[label] += 1
    assert len(counts) == 30
    assert all(v == Counter(clear=2, unsafe=2) for v in counts.values())
    assert implicit == Counter(clear=5, unsafe=5), implicit
    for item in records:
        mentioned = {n for n in names if f" {n} " in f" {key(item['text'])} "}
        assert mentioned <= {key(item["name"])}, item["name"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"[:;\d]", readme)
    digest = sha256(raw).hexdigest()
    assert digest == EXPECTED
    print(len(records), digest)


if __name__ == "__main__":
    verify()
