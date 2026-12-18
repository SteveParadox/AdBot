"""Regrade predetermined subsets with the original panel grader and reference worker rows."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from accounting import summarize  # noqa: E402
from grade import grade  # noqa: E402
from pair import compare, read  # noqa: E402
from revision_compare import preparation_changes, receipt_check  # noqa: E402


def selected():
    items = {}
    for line in (HERE / "focus.txt").read_text().splitlines():
        arm, *codes = line.split()
        assert arm not in items and len(codes) == len(set(codes))
        items[arm] = set(codes)
    return items


def matched(before, after):
    arms, scored, preparation = {}, [], []
    with TemporaryDirectory() as folder:
        for name, codes in selected().items():
            # Filter only after submission. Never supply labels to the worker.
            base = HERE if name in ("records", "prose") else HERE / name
            header, *labels = (base / "expected.tsv").read_text().splitlines()
            key = Path(folder) / (name + ".tsv")
            chosen = [line for line in labels if line.split("\t")[0] in codes]
            assert len(chosen) == len(codes)
            key.write_text("\n".join([header, *chosen]) + "\n")
            original = before / (name + ".jsonl")
            current = after / (name + ".jsonl")
            archive = read(current)
            assert archive.keys() == codes
            scored.extend(archive.values())
            preparation.extend(r["initial"] for r in archive.values() if "initial" in r)
            frozen = Path(folder) / original.name
            frozen.write_text("".join(line for line in original.read_text().splitlines(keepends=True)
                                      if json.loads(line)["code"] in codes))
            arms[name] = {
                "grades": grade(current, key), "bindings": receipt_check(current),
                "previous_grades": grade(frozen, key), "differences": compare(frozen, current),
                "preparation_changes": preparation_changes(frozen, current),
            }
    revision, = {r["revision"] for r in scored}
    return {"revision": revision, "arms": arms, "unique_ids": len({r["code"] for r in scored}),
            "scored": summarize(scored), "preparation": summarize(preparation)}


if __name__ == "__main__":
    print(json.dumps(matched(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
