"""Count component-level compatibility limits in the older interfaces without changing their scores."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from crosscheck import LEGACY_REVISIONS, PINS, check, decode, locked, source, verify


def count(panel, directory):
    rows, _ = source(panel)
    results = {}
    for name, revision in zip(("main", "original-pr40"), LEGACY_REVISIONS, strict=True):
        folder = directory / name
        check(verify(panel, folder, revision)["mode"] == "legacy", "wrong method")
        score = decode((folder / "score.json").read_bytes())
        methods = decode(locked(folder / "receipts.json", score["receipts_sha256"]))["rows"]
        details = {x["id"]: x["method"] for x in methods}
        check(set(details.values()) <= {"legacy_routed_entity", "legacy_fallback_entity"}, "method changed")
        coverage = {}
        for mode in ("semantic", "exact_label", "exact_tag"):
            examples = [x for x in rows if x["operation"] == mode]
            counts = Counter(details[x["id"]] for x in examples)
            coverage[mode] = {
                "n": len(examples), "routed": counts["legacy_routed_entity"],
                "fallback": counts["legacy_fallback_entity"],
                "target_type_not_expressible": sum("target_type" in x for x in examples),
            }
        results[name] = coverage
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    counts = {panel: count(panel, args.root / panel) for panel in PINS}
    with args.out.open("x") as stream:
        json.dump(counts, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
