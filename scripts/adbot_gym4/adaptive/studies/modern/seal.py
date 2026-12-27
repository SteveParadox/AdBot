"""Commit to all available prediction files before opening either answer file."""

from __future__ import annotations

from argparse import ArgumentParser
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from predict import (  # noqa: E402
    COMMIT,
    COMPILER,
    PROTOCOL,
    SPECS,
    SPLITS,
    VARIANTS,
    METHODS,
    LABELS,
    digest,
)


def inspect_run(folder, variant):
    path = folder / variant / "freeze.json"
    meta = json.loads(path.read_text())
    if (
        meta["variant"] != variant
        or meta["compiler"] != COMMIT
        or meta["modules"] != COMPILER
        or meta["protocol"] != PROTOCOL
        or digest(HERE / "protocol.md") != PROTOCOL
        or meta["scripts"]
        != {k: digest(HERE / k) for k in ("assets.py", "predict.py", "protocol.md")}
        or meta["assets"]
        != {k: list(SPECS[k]) for k in (variant, "config", "tokenizer")}
        or meta["inputs"] != {k: list(v) for k, v in SPLITS.items()}
    ):
        raise ValueError("Changed inputs or prediction logic")
    for split, (n, _) in SPLITS.items():
        data = folder / variant / (split + ".jsonl")
        if digest(data) != meta["results"][split]["sha256"]:
            raise ValueError("Changed predictions")
        rows = list(map(json.loads, data.read_bytes().splitlines()))
        if len(rows) != n or len({r["id"] for r in rows}) != n:
            raise ValueError("Missing or duplicate item")
        for r in rows:
            if set(r["results"]) != set(METHODS):
                raise ValueError("Incomplete ablation")
            for decision in r["results"].values():
                if (
                    decision["label"] not in (*LABELS, "error")
                    or type(decision["contradiction"]) is not bool
                ):
                    raise ValueError("Bad label")
                if not (
                    0 <= decision["calls"] <= 4
                    and 0 <= decision["tokens"] <= decision["padded"] <= 16384
                    and 0 <= decision["pairs"] <= 32 * decision["calls"]
                    and (
                        decision["wall_us"] <= 180_000_000
                        or decision["label"] == "error"
                    )
                ):
                    raise ValueError("Resource overrun")
    return digest(path)


def check(folder):
    obj = json.loads((folder / "sealed.json").read_bytes())
    if (
        not obj["runs"]
        or obj["program"] != digest(HERE / "seal.py")
        or set(obj["runs"]).difference(VARIANTS)
        or obj["runs"] != {v: inspect_run(folder, v) for v in obj["runs"]}
    ):
        raise ValueError("Mismatched seal")
    return obj


def seal(folder, skip):
    if len(skip) != len(set(skip)) or set(skip).difference(VARIANTS):
        raise ValueError("Unknown unavailable method")
    hashes = {v: inspect_run(folder, v) for v in VARIANTS if v not in skip}
    if not hashes:
        raise ValueError("No model results")
    obj = {
        "runs": hashes,
        "unavailable": sorted(skip),
        "program": digest(HERE / "seal.py"),
        "time": datetime.now(timezone.utc).isoformat(),
    }
    with (folder / "sealed.json").open("x") as stream:
        stream.write(json.dumps(obj, sort_keys=True, indent=2) + "\n")
    check(folder)
    print(digest(folder / "sealed.json"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--unavailable", action="append", choices=VARIANTS, default=[])
    args = parser.parse_args()
    seal(args.folder, args.unavailable)
