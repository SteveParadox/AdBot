#!/usr/bin/env python3
"""Interleaved offline process measurements, independent of task grading."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


def profile(before: Path, after: Path):
    probe = Path(__file__).resolve().with_name("benchmark_skill_validation.py")
    expected = sha256(probe.read_bytes()).hexdigest()
    for block, order in enumerate([("before", "after"), ("after", "before")] * 2, start=1):
        for arm in order:
            tree = before if arm == "before" else after
            result = subprocess.run([sys.executable, str(probe), "--tree", str(tree), "--repeats", "2"],
                                    stdout=subprocess.PIPE, check=True, text=True)
            data = json.loads(result.stdout)
            if data["script_sha256"] != expected:
                raise RuntimeError("Benchmark changed")
            # Keep the second trial for paired timing. Process CPU and RSS
            # include both trials, dynamic application imports and first setup.
            warm = data["trials"][1]
            profile = {"block": block, "arm": arm, "script_sha256": expected, **data["environment"],
                       "approval_ms": warm["approval_ms"], "validation": warm["validation"]}
            for key in ("inactive", "approved", "boundary"):
                items = [r for r in (warm["boundary"] if key == "boundary" else warm["report"])
                         if r.get("arm", key) == key]
                if any(not row.get("unchanged", True) for row in items):
                    raise RuntimeError("A report changed an authoritative row")
                profile[key] = {item["case"]: item["elapsed_ms"] for item in items}
                profile[key + "_passed"] = sum(item["passed"] for item in items)
            print(json.dumps(profile, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    args = parser.parse_args()
    profile(args.before, args.after)
