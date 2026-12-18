"""Replay the public catalog panels at the pinned #42 evidence revision.

The editorial perturbation and source are paired. They share a worker and
cache, so timings for these two views are not independent measurements.
"""
import argparse
import json
import os
from pathlib import Path
import sys


def cases(root):
    sys.path.insert(0, str(root / "layout-transfer"))
    import observe

    for panel in observe.transfer.ALL:
        for row, _ in observe.transfer.cases(panel, observe.transfer.NEWDEV):
            if row["operation"] == "semantic":
                yield row, observe.transform(row)[1]


def replay(backend, evidence, shard, fp):
    sys.path.insert(0, str(backend))
    from app.agent import membership, offline_nli

    if (Path(membership.__file__).resolve().parents[2] != backend or not offline_nli.installed()
            or os.environ["ADBOT_OFFLINE_SEMANTICS"] != "installed"
            or os.environ["ADBOT_AI_PROVIDER"] != "disabled" or os.environ["ADBOT_AI_FALLBACK_PROVIDER"] != "disabled"):
        raise RuntimeError("Run from a clean checkout with installed assets and disabled providers")
    for i, pair in enumerate(list(cases(evidence))[shard::3]):
        if i % 32 == 0:
            model = offline_nli.LocalInference(512, 180)
        result = [pair[0]["id"]]
        for row in pair:
            if "truth" in row or "kind" in row:
                raise ValueError("Invalid classifier input")
            before = model.usage.copy()
            decision, = membership.evaluate([row], model=model)
            cost = [model.usage[k] - before[k] for k in ("pairs", "tokens", "cache_hits", "unavailable")]
            if cost[0] + cost[2] > 8 or cost[3] or row["id"] != decision["id"]:
                raise ValueError(f"Invalid or unavailable result for {row['id']}")
            result.append([decision["prediction"], decision["method"], *cost[:3]])
        print(json.dumps(result, separators=(",", ":")), file=fp, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("backend", type=Path)
    cli.add_argument("evidence", type=Path)
    cli.add_argument("shard", type=int, choices=[0, 1, 2])
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    with args.out.open("x") as out:
        replay(args.backend.resolve(), args.evidence.resolve(), args.shard, out)
