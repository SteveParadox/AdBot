"""Regrade archived public diagnostics with the predecessor's unchanged scoring functions."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "transfer-v12"))
import report  # noqa: E402


def read_results(folder, side, long_root):
    report.RAW = folder
    result = {panel: report.diagnostic(panel, side) for panel in ("holdout", "challenge", "replica")}
    if long_root is not None:
        result["long"] = report.long_catalog(long_root, side)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--long-root", type=Path)
    args = parser.parse_args()
    before = read_results(report.RAW, "final", args.long_root)
    after = read_results(args.candidate, "union", args.long_root)
    comparison = {}
    for key, base in before.items():
        new = after[key]
        assert base["rows"] == new["rows"]
        if key != "long":
            old_rows = report.read(HERE.parent / "transfer-v12" / "raw" / f"{key}-final.jsonl")
            new_rows = report.read(args.candidate / f"{key}-union.jsonl")
            assert all(a[0] == b[0] for a, b in zip(old_rows, new_rows, strict=True))
            changed = sum(a[1] != b[1] for a, b in zip(old_rows, new_rows, strict=True))
        else:
            changed = None
        comparison[key] = {"before": base, "after": new, "changed_decisions": changed}
    print(json.dumps(comparison, indent=2, allow_nan=False))
