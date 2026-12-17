"""Run, replay or compare isolated Stage 4 diagnostics."""

import argparse
from pathlib import Path

from . import runner
from .frozen import SPLITS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    verbs = parser.add_subparsers(dest="action", required=True)
    run = verbs.add_parser("run", help="measure one frozen split in isolated offline Docker")
    run.add_argument("--revision", required=True, help="full local commit SHA")
    run.add_argument("--split", required=True, choices=SPLITS)
    run.add_argument("--trials", type=int, default=1)
    run.add_argument("--assets", type=Path, help="trusted prefix with the pinned optional semantic installation")
    run.add_argument("--out", required=True, type=Path)
    replay = verbs.add_parser("replay", help="independently regrade a saved artifact")
    replay.add_argument("artifact", type=Path)
    compare = verbs.add_parser("compare", help="compare two regraded artifacts on the same split")
    compare.add_argument("left", type=Path)
    compare.add_argument("right", type=Path)
    compare.add_argument("--out", required=True, type=Path)
    for sub in (run, replay, compare):
        sub.add_argument("--sealed", type=Path, help="directory holding the committed heldout files before disclosure")
    args = parser.parse_args()
    if args.action == "run":
        fingerprint = runner.run(args.revision, args.split, args.trials, args.out, args.sealed, args.assets)
    elif args.action == "replay":
        report, fingerprint = runner.replay(args.artifact, args.sealed)
        for i, trial in enumerate(report["trials"], 1):
            print(f"Regraded {report['split']} trial {i}  {trial['metrics']['primary']['pass']}")
    else:
        comparison = runner.compare(args.left, args.right, args.sealed)
        fingerprint = runner.save(args.out, comparison)
        print(f"Compared {comparison['unique_tasks']} unique probes over {len(comparison['trials'])} trials")
    print("Artifact SHA-256", fingerprint)


if __name__ == "__main__":
    main()
