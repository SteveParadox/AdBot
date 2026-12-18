"""Reproduce alternate recipient, proximity, and omission probes independently."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from transfer import ALL, HERE, NEWDEV, cases
from frames import collect


def checks(review):
    reading = review.reading
    recipient = reading.audience
    if recipient:
        perspective = "you" if recipient in {"me", "us", "myself", "ourselves"} else recipient
        for name, claim in (
            ("target", f"This offering is intended for {recipient}."),
            ("serve", f"This can serve {recipient}."),
            ("offer", f"This is available for {perspective}."),
            ("get", f"I can get this for {recipient}."),
            ("deliver", f"They provide this for {perspective}."),
            ("fulfill", f"This can be provided for {perspective}."),
            ("customer", f"Someone can obtain it for {perspective}."),
        ):
            yield name, claim, False
        yield "actual", f"This offering is available for {perspective}.", True
        yield "usable", f"This can be used for {perspective}.", True
        if recipient != perspective:
            for i, claim in enumerate((
                "They perform the work for a customer.", "They do this for you.",
                "They provide the service directly to clients.", "They will do the work on my behalf.",
            )):
                yield f"customer_{i}", claim, False
                yield f"person_{i}", claim, True
    for word, value in reading.conditions:
        if word == "near":
            frames = ("It is near", "This takes place near", "It is in the area of", "It is at or near",
                      "They are close to")
        else:
            frames = ("This can be used without", "They offer it without", "This is available without",
                      "You do not need", "You can get this without")
        for i, frame in enumerate(frames):
            yield f"{word}_{i}", f"{frame} {value}.", False
            yield f"{word}_{i}_p", f"{frame} {value}.", True


def run(backend, newdev, scores, compute):
    sys.path.insert(0, str(backend.resolve()))
    from app.agent import membership, offline_nli

    if membership.POLICY_VERSION != "membership-v3.3":
        raise ValueError("Use the pre-commission scope revision")
    pairs = {}
    for panel in ALL:
        for item, _ in cases(panel, newdev):
            if item["operation"] != "semantic":
                continue
            r = membership.prepare(item)
            if not isinstance(r, membership.Review) or r.label_only or not r.reading.features["scope_gap"]:
                continue
            for name, claim, primary in checks(r):
                asset = offline_nli.PRIMARY if primary else offline_nli.COUNTER
                msg = json.dumps((asset.revision, r.evidence, claim), separators=(",", ":"))
                key = hashlib.sha256(msg.encode()).hexdigest()[:32]
                pairs.setdefault(name, {}).setdefault(key, (r.evidence, claim, asset))
    if compute:
        collect(pairs, offline_nli, compute)
    rows = list(map(json.loads, (compute or scores).read_text().splitlines()))
    expected = {(k, name) for name, special in pairs.items() for k in special}
    if {(r["key"], r["name"]) for r in rows} != expected or len(rows) != len(expected):
        raise ValueError("Incomplete or changed probe set")
    print(json.dumps({"pairs": len(rows), "tokens": sum(r["tokens"] for r in rows),
                      "cpu_seconds": sum(r["cpu"] for r in rows)}, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--scores", type=Path, default=HERE / "results" / "scope-explore.jsonl")
    cli.add_argument("--compute", type=Path)
    args = cli.parse_args()
    run(args.backend, args.newdev, args.scores, args.compute)
