"""Offline adversarial replay of the changed-input receipt contract."""
from argparse import ArgumentParser
from pathlib import Path
import json
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import check_sources, summarize  # noqa: E402


def faults(header, rows):
    yield [header, rows[0], *rows]
    yield [header, *rows[:-1]]
    yield [dict(header, data="changed"), *rows]
    yield [dict(header, revision="changed"), *rows]
    yield [dict(header, asset="changed"), *rows]
    yield [header, *reversed(rows)]
    for key, value in (("pairs", 9), ("unavailable", 1), ("cache_hits", -1), ("elapsed_us", False)):
        yield [header, dict(rows[0], usage={**rows[0]["usage"], key: value}), *rows[1:]]
    for change in (
        {"method": "unavailable"},
        {"prediction": "unknown", "excerpt": "misplaced"},
        {"prediction": "match", "excerpt": None},
        {"prediction": "nonmatch", "excerpt": "fabrication"},
        {"prediction": "not_a_verdict"},
    ):
        yield [header, dict(rows[0], **change), *rows[1:]]


def check(source, panels):
    approved = summarize(source)
    check_sources(source, panels)
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name in ("baseline.jsonl", "candidate.jsonl", "projection.json", "manifest.json"):
            shutil.copyfile(source / name, root / name)
        output = root / "candidate.jsonl"
        assert summarize(root) == approved
        header, *rows = [json.loads(line) for line in output.read_text().splitlines()]
        count = 0
        for mutation in faults(header, rows):
            output.write_text("".join(json.dumps(row) + "\n" for row in mutation))
            try:
                summarize(root)
            except ValueError:
                count += 1
                continue
            raise RuntimeError("Malformed report passed")
        manifest = root / "manifest.json"
        report = json.loads(manifest.read_text())
        row = next(iter(report["changed"].values()))
        row["truth"] = "nonmatch" if row["truth"] == "match" else "match"
        manifest.write_text(json.dumps(report))
        try:
            check_sources(root, panels)
        except ValueError:
            count += 1
        else:
            raise RuntimeError("Altered reference passed")
        print("Valid paired report reproduced and", count, "receipt and label mutations rejected.")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("pair", type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    check(args.pair, args.source)
