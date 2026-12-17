"""Repeat the frozen local replay in rotating order against three trusted source archives."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
NAMES = ("main", "integrated", "candidate")


def outcome(record):
    return {key: value for key, value in record.items() if key != "duration_ms"}


def measure(archives, scratch, repetitions):
    references = {name: json.loads((HERE / (name + ".json")).read_bytes()) for name in NAMES}
    order = [trial["id"] for trial in references["main"]["trials"]]
    result = {"order": order, "replays": [], "summary": {}}
    for repetition in range(repetitions):
        start = repetition % len(NAMES)
        for name in NAMES[start:] + NAMES[:start]:
            tree = (archives / name).resolve(strict=True)
            out = scratch / (name + ".json")
            subprocess.run([sys.executable, "-IB", str(HERE / "replay.py"), str(tree), str(out)],
                           cwd=scratch, stdout=subprocess.DEVNULL, check=True)
            observed = json.loads(out.read_bytes())
            ref = references[name]
            for key in ("probes_sha256", "app_sha256", "legacy", "totals"):
                if observed[key] != ref[key]:
                    raise ValueError(f"Replay drift on {name} {key}")
            rows = observed["trials"]
            if ([row["id"] for row in rows] != order
                    or [outcome(row) for row in rows] != [outcome(row) for row in ref["trials"]]):
                raise ValueError(f"Observations changed on {name}")
            result["replays"].append({"round": repetition + 1, "name": name, "resources": observed["resources"],
                                      "duration_ms": [row["duration_ms"] for row in rows]})
    for name in NAMES:
        runs = [row for row in result["replays"] if row["name"] == name]
        timings = [t for row in runs for t in row["duration_ms"]]
        result["summary"][name] = {"unique": len(order), "attempts": len(timings),
                                   "median_ms": round(median(timings), 4),
                                   "p95_ms": sorted(timings)[ceil(.95 * len(timings)) - 1],
                                   "peak_rss_kib": max(row["resources"]["process_peak_rss_kib_linux"] for row in runs),
                                   "sum_cpu_s": round(sum(row["resources"]["cpu_s"] for row in runs), 4)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, help="Parent of main, integrated and candidate source directories")
    parser.add_argument("out", type=Path)
    parser.add_argument("--repetitions", type=int, choices=range(1, 10), default=6)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        data = measure(args.archives, Path(directory), args.repetitions)
    args.out.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(data["summary"])
