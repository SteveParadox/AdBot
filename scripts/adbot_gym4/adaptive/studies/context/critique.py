"""Paired diagnostic on already-graded public application forecasts."""

import argparse
from pathlib import Path

from ....frozen import parse, canonical
from ...challenges import assess_runs
from ...trial import load, HERE
from ...grade import grade


def compare(files):
    commitments = parse((HERE / "panels.json").read_bytes())["phase3"]
    observations, keys = load(HERE / "public/phase3", commitments)
    runs = {}
    for arm, file in zip(("D", "E", "F"), files, strict=True):
        run = parse(file.read_bytes())
        if (
            run["arm"] != arm
            or run["commitments"] != commitments
            or run["split"] != "phase3"
            or runs
            and any(run[k] != runs["D"][k] for k in ["build", "source"])
        ):
            raise ValueError("Mismatched study arms")
        computed = grade(observations, keys, run["rows"])
        if canonical(list(computed)) != canonical([run["summary"], run["judged"]]):
            raise ValueError("Inconsistent record")
        runs[arm] = run
    results = assess_runs(observations, keys, runs)
    return {k: results[k] for k in ("overlap", "changes")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs=3, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.write_bytes(canonical(compare(args.files)))
