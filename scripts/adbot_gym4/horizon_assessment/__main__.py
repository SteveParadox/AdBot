"""Isolated paired horizon trial. Only 'run' touches the Docker daemon."""

import argparse
from pathlib import Path

from . import trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", type=Path, required=True)
    commands = parser.add_subparsers(dest="mode", required=True)
    run = commands.add_parser("run")
    run.add_argument("--revision", required=True)
    run.add_argument("--arm", type=Path, required=True)
    run.add_argument("--resume", action="store_true")
    replay = commands.add_parser("replay")
    replay.add_argument("--arm", type=Path, required=True)
    replay.add_argument("--out", type=Path, required=True)
    compare = commands.add_parser("compare")
    compare.add_argument("--baseline", type=Path, required=True)
    compare.add_argument("--candidate", type=Path, required=True)
    compare.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "run":
        print("Arm seal SHA-256", trial.run(args.materials, args.arm, args.revision, args.resume))
    elif args.mode == "replay":
        trial.export(args.out, trial.replay(args.materials, args.arm))
    else:
        trial.export(args.out, trial.compare(args.materials, args.baseline, args.candidate))


if __name__ == "__main__":
    main()
