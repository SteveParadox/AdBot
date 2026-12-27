"""Post-score attribution audit. Read only completed, public runs."""

import argparse
from collections import Counter
from pathlib import Path

from scripts.adbot_gym4.adaptive.studies.nli.predict import output, verify
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.frozen import parse

from ..assess import references
from ..infer import PANELS, inputs
from ..policy import records, winner
from .links import checks, logits


def obstacle(row, prediction, required):
    known = {b["index"] for b in prediction["links"]}
    answers = prediction["results"]
    actual = answers["signed"]["actual"]
    if required - known:
        return "missing_link"
    if actual["label"] == "match":
        return "recovered" if required == set(actual["evidence"]) else "citation_error"
    flags = checks(observable(row), prediction["links"])
    if flags["qualified"] or flags["proof"] == "nonmatch":
        return "deterministic_hold"
    if all(winner(logits(prediction["trace"], k)) != 1 for k in ("small", "base")):
        return "no_positive_vote"
    return "opposing_partial" if answers["joint"]["actual"]["label"] == "match" else "pooled"


def audit(run, report):
    summary = parse(report.read_bytes())
    meta = parse((run / "forecasts.json").read_bytes())
    if meta != summary["manifest"] or any(meta["panels"][name]["errors"] for name in PANELS):
        raise ValueError("Need a completed run without inference errors")
    result = {}
    for panel in PANELS:
        path = run / f"{panel}.jsonl"
        verify(path, meta["panels"][panel]["outputs"])
        source, digest = inputs(panel)
        verify(source, digest)
        rows, keys, commitment = references(panel, records(source))
        if commitment != summary["results"][panel]["keys"]:
            raise ValueError("Mismatched host keys")
        external, removal = Counter(), Counter()
        for row, key, prediction in zip(rows, keys, records(path), strict=True):
            required = {i for i, p in enumerate(row["passages"]) if p["id"] in key["evidence"]}
            if key["label"] == "match" and any(
                row["passages"][i]["subject"] != row["entity"] for i in required
            ):
                external[obstacle(row, prediction, required)] += 1
            before, after = (prediction["results"][name]["actual"] for name in ("review", "signed"))
            if before["label"] != after["label"]:
                raise ValueError("Citation selection changed a verdict")
            if before["evidence"] != after["evidence"]:

                def exact(proposal):
                    return int(proposal["label"] == key["label"] and set(proposal["evidence"]) == required)

                change = exact(after) - exact(before)
                removal[after["label"] + {-1: "_loss", 0: "_unchanged", 1: "_gain"}[change]] += 1
        result[panel] = dict(external_positives=external, pruned=removal)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    cli.add_argument("report", type=Path)
    args = cli.parse_args()
    print(output(audit(args.run, args.report)), end="")
