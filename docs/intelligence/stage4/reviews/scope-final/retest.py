"""Recompute retest grades and digests without running the application."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from grade import grade  # noqa: E402
from legacy_quality import summarize as quality  # noqa: E402
from memory_grade import summarize as memory  # noqa: E402
from pair import compare  # noqa: E402
from sensitivity import sensitivity  # noqa: E402
from transfer_memory_grade import summarize as transfer_memory  # noqa: E402


def verify(root, candidate, *, write=False, additional=False, cross=False):
    def save(name, value):
        path = root / (name + ".json")
        if write and not path.exists():
            path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        assert json.loads(path.read_text()) == value, path.name

    panels = ["records", "prose", "transfer"]
    if additional or cross:
        panels.append("check2")
    if cross:
        panels.append("cross")
    archives = [*panels, "memory", "carryover"]
    assert set(root.glob("*.jsonl")) == {root / (name + ".jsonl") for name in archives}
    for name in archives:
        archive = root / (name + ".jsonl")
        rows = [json.loads(line) for line in archive.read_text().splitlines()]
        assert all(r["revision"] == candidate for r in rows)
        assert all(not row.get("unexpected") for row in rows)
        if name in panels:
            labels = HERE / "expected.tsv" if name in ("records", "prose") else HERE / name / "expected.tsv"
            count = grade(archive, labels)
            save(name, count)
            save(name + "-sensitivity", sensitivity(count, labels))
            if name in ("records", "prose"):
                baseline = HERE / ("decimal-records.jsonl" if name == "records" else "decimal-run.jsonl")
                save(name + "-paired", compare(baseline, archive))
                save(name + "-quality", quality(archive))
            elif name == "transfer" and not candidate.startswith("e547b6a"):
                save(name + "-paired", compare(HERE / "retest-e547b6a/transfer.jsonl", archive))
            elif name == "check2" and cross:
                save(name + "-paired", compare(HERE / "retest-b7dff73/check2.jsonl", archive))
        elif name == "memory":
            save(name, memory(archive))
        elif name == "carryover":
            save(name, transfer_memory(archive))
    manifest = root / "SHA256SUMS"
    hashes = "".join(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
                     for path in sorted(root.iterdir()) if path.is_file() and path != manifest)
    if write and not manifest.exists():
        manifest.write_text(hashes)
    assert manifest.read_text() == hashes
    print("Exact archives and retest grades verified", candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("candidate")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--additional", action="store_true")
    parser.add_argument("--cross", action="store_true", help="Include both supplemental matched panels")
    args = parser.parse_args()
    verify(args.directory, args.candidate, write=args.write, additional=args.additional, cross=args.cross)
