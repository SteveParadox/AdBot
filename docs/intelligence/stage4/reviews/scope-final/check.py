"""Check canonical scenario data and independently regenerate all archived public grades."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import CASES  # noqa: E402
from grade import grade  # noqa: E402
from legacy_quality import summarize as quality  # noqa: E402
from memory_grade import summarize as memory  # noqa: E402
from pair import compare  # noqa: E402
from sensitivity import sensitivity  # noqa: E402


def check(filename, result):
    assert json.loads((HERE / filename).read_text()) == result, filename


def main():
    canonical = json.dumps([asdict(question) for question in CASES], sort_keys=True, separators=(",", ":"))
    assert sha256(canonical.encode()).hexdigest() == (HERE / "CASES.sha256").read_text().strip()
    for name in ("original", "structured", "decimal-run", "decimal-records"):
        check(name + ".json", grade(HERE / (name + ".jsonl")))
    for original, later in (("original", "decimal-run"), ("structured", "decimal-records")):
        pairs = compare(HERE / (original + ".jsonl"), HERE / (later + ".jsonl"))
        check(later + "-paired.json", pairs)
        assert not pairs["decision_changes"]
        check(later + "-sensitivity.json", sensitivity(grade(HERE / (later + ".jsonl")), HERE / "expected.tsv"))
    for name in ("legacy", "decimal-records"):
        check(name + "-quality.json", quality(HERE / (name + ".jsonl")))
    check("memory-before.json", memory(HERE / "memory-before.jsonl"))
    print("Public snapshot checks passed")


if __name__ == "__main__":
    main()
