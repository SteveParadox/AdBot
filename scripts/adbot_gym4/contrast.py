"""Unscored same-record contrast using only published development inputs."""

import argparse
import tempfile
from pathlib import Path

from . import frozen, runner, sandbox


def contrast(subject, alternative):
    if (
        not alternative.strip()
        or len(alternative) > 160
        or not alternative.isprintable()
        or subject.casefold() == alternative.casefold()
    ):
        raise ValueError("Supply two distinct subject phrases")
    originals = [
        c.input
        for c in frozen.load("development")
        if c.domain == "semantic_classification" and c.input["subject"] == subject
    ]
    if not originals or len(originals) > 32:
        raise ValueError("Select a public development subject containing one to 32 records")
    alternatives = [
        {**row, "subject": alternative, "objective": row["objective"].replace(subject, alternative)}
        for row in originals
    ]
    return originals + alternatives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--alternative", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    items = contrast(args.subject, args.alternative)
    requests = [{"task": "matrix", "mode": "primary", "input": {"items": items}}]
    with tempfile.TemporaryDirectory(prefix="gym4-") as temporary:
        folder = Path(temporary).resolve()
        build = sandbox.stage(folder, args.revision, args.assets)
        response, seconds = sandbox.isolated(folder, requests, semantic=args.assets is not None)
        (row,) = response["worker"]["rows"]
        runner.validate(row)
    if "error" in row or not isinstance(row["actual"], list) or len(row["actual"]) != len(items):
        raise ValueError("No complete paired response")
    report = {
        "status": "exploratory_unscored",
        "source": frozen.MANIFEST,
        "inputs": items,
        "build": build,
        "container_seconds": seconds,
        "measured": response,
    }
    print("Unscored observation SHA-256", runner.save(args.out, report))


if __name__ == "__main__":
    main()
