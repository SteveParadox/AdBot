"""Measure the isolated parser fix only where reading the objective changed."""

import argparse
from dataclasses import asdict
import importlib.util
from pathlib import Path
import sys

from transfer import ALL, INPUTS, NEWDEV, batches, replay


def changed(previous_backend, backend, newdev):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent.membership_signals import read

    path = previous_backend / "app" / "agent" / "membership_signals.py"
    spec = importlib.util.spec_from_file_location("app.agent.old_signals", path)
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    for panel, start, records in batches(newdev, ALL):
        delta = []
        for row in records:
            if row["operation"] != "semantic":
                continue
            subject = " ".join(row["subject"].casefold().split())
            if asdict(read(row, subject)) != asdict(previous.read(row, subject)):
                delta.append(row)
        if delta:
            yield panel, start, delta


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--previous-backend", type=Path, required=True)
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    replay.batches = lambda path: changed(args.previous_backend, args.backend, path)
    replay.DIGEST = INPUTS
    replay.replay(args.backend, args.revision, args.newdev, args.out)
