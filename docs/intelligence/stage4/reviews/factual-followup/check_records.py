"""Compare the same 90 public/browser jobs and six diagnostics across two revisions."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "factual-repeat"
sys.path.insert(0, str(PRIOR))


def main(write):
    from audit import digest, rows, score, verify_fresh

    hashes = {}
    summary = {}
    table = io.StringIO()
    writer = csv.writer(table, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "group",
            "case",
            "expected_complete",
            "original",
            "repeat",
            "original_outcome",
            "repeat_outcome",
            "original_strategy",
            "repeat_strategy",
            "observations",
            "claims",
        ]
    )
    archive = json.loads((PRIOR / "summary.json").read_text())
    for group in ["fresh", "controls"]:
        expected = PRIOR / (group + ".expected.json")
        assert digest(expected) == archive["sha256"][expected.name]
        inputs = json.loads(expected.read_text())
        summary[group] = {}
        for mode in ["site", "public"]:
            cases = [c for c in inputs if c["key"].startswith(mode + "_")]
            name = group + "/" + mode + ".raw.jsonl"
            assert digest(PRIOR / name) == archive["sha256"][name]
            hashes[name] = hashlib.sha256((HERE / name).read_bytes()).hexdigest()
            earlier = rows(PRIOR / name)
            run = rows(HERE / name)
            for c, before, after in zip(cases, earlier, run, strict=True):
                verify_fresh(c, before)
                verify_fresh(c, after)
                writer.writerow(
                    [
                        group,
                        c["key"],
                        "yes" if c["expect"] else "no",
                        before["decision"],
                        after["decision"],
                        before["outcome"],
                        after["outcome"],
                        before.get("strategy") or "-",
                        after.get("strategy") or "-",
                        len(after["evidence"]),
                        len(after["claims"]),
                    ]
                )
            summary[group][mode] = {
                "original": score(earlier),
                "repeat": score(run),
                "changed": [
                    r["key"]
                    for old, r in zip(earlier, run, strict=True)
                    if old["decision"] != r["decision"]
                ],
                "still_adverse": [r["key"] for r in run if r["decision"] != "match"],
            }
    metadata = {"groups": summary, "sha256": hashes}
    for filename, content in [
        ("summary.json", json.dumps(metadata, indent=2) + "\n"),
        ("index.tsv", table.getvalue()),
    ]:
        path = HERE / filename
        if write:
            path.write_text(content)
        assert path.read_text() == content
    print("Archived job decisions and publication checks verified.")
    for group, modes in summary.items():
        for mode, data in modes.items():
            print(
                group,
                mode,
                data["repeat"]["match"],
                "of",
                data["repeat"]["cases"],
                "matched",
                data["still_adverse"],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
