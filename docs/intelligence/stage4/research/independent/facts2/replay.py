"""Replay one frozen suite on a local checkout, never on a production database."""

import argparse
import json
import sys
from pathlib import Path

import local
from claimcheck import exercise as checked_claims
from paired import exercise as paired
from public import exercise as web
from publications import exercise as boundary
from website import exercise as agent

SUITES = {
    "public": web,
    "website": agent,
    "route": agent,
    "publication": boundary,
    "pair": paired,
    "claims": checked_claims,
    "smoke": web,
    "sitesmoke": agent,
    "pubsmoke": boundary,
    "replaycheck": checked_claims,
    "rerun": agent,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    parser.add_argument("backend", type=Path, help="Path to the local backend directory")
    parser.add_argument("destination", type=Path, help="New scratch directory, separate from the archive")
    parser.add_argument("keys", nargs="*", help="Optional case identifiers. Omit to run the whole suite.")
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    folder = args.destination.resolve()
    if folder == source:
        parser.error("Choose a new output directory to protect the archived observations.")
    folder.mkdir(parents=True, exist_ok=True)
    run = args.suite
    if (folder / f"{run}.raw.jsonl").exists():
        parser.error("This suite already has an output. Supply a new directory.")
    cases = json.loads((source / f"{run}.expected.json").read_text())
    if args.keys:
        cases = [c for c in cases if c["key"] in args.keys]
        if set(args.keys) != {c["key"] for c in cases}:
            parser.error("Unknown case identifier for this suite.")
    local.HOME = folder
    local.run(run, args.backend, cases, SUITES[run], memory=any(c.get("memory") for c in cases))
    rows = list(map(json.loads, (folder / f"{run}.raw.jsonl").read_text().splitlines()))
    if [r["key"] for r in rows] != [c["key"] for c in cases] or any(r.get("error") for r in rows):
        return 2
    diverged = [
        r["key"]
        for r in rows
        if r["judgment"] != "as_expected"
        or r.get("memory_matches") is False
        or r.get("claim_matches") is False
    ]
    print("Differences from expected outcomes", len(diverged), diverged)
    partial = [r["key"] for r in rows if r.get("site_partial_labeled")]
    if partial:
        print("Partial excerpts with positive objective citations for manual review", partial)
    return 1 if diverged else 0


if __name__ == "__main__":
    sys.exit(main())
