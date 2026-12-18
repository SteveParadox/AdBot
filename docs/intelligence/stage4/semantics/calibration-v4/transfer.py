"""Extend the prior development replay with a separately retired catalog panel."""

import argparse
import json
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent
NEWDEV = SOURCES / "released-newdev"

sys.path.insert(0, str(SOURCES / "calibration-v3"))
import panels  # noqa: E402
import replay  # noqa: E402

TRAIN = panels.CALIBRATION + ("newdev",)
DIAGNOSTIC = panels.DIAGNOSTIC + ("stress",)
ALL = TRAIN + DIAGNOSTIC
DIGEST = {
    "constraint-stress.json": "8d77b19393968127fa69be3ca5098f213127fae2582cf8489710bd98b5f52469",
    "development.json": "2784ba726c65586282a6e9278181e7d7db9ff3baa91499edf0a3d84fd0667067",
    "development.annotations.json": "8d0da156ec7bf6a6a2140eeec30cbcef3e7b64462315bf5cd6e0f67ec52d0525",
}


INPUTS = {
    **panels.DIGEST, **{("newdev/" if k.startswith("development") else "") + k: v for k, v in DIGEST.items()}
}


def read_newdev(root, name):
    data = (root / "original" / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST[name]:
        raise ValueError(f"Retired panel changed in {name}")
    return json.loads(data)


def stress():
    data = (HERE / "constraint-stress.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST["constraint-stress.json"]:
        raise ValueError("Stress diagnostics changed")
    for group in json.loads(data):
        catalog = group["catalog"]
        for i, (name, description, *labels) in enumerate(group["records"]):
            for j, (subject, truth) in enumerate(zip(group["subjects"], labels, strict=True)):
                key = hashlib.sha256(f"stress/{catalog}/{i}/{j}".encode()).hexdigest()[:24]
                row = {
                    "id": key, "operation": "semantic", "objective": f"Find {subject}.", "subject": subject,
                    "name": name, "description": description,
                }
                annotation = {"truth": truth, "stratum": "stress", "catalog": catalog, "task": f"{catalog}-{j}"}
                yield row, annotation


def cases(panel, newdev):
    if panel == "stress":
        yield from stress()
    elif panel == "newdev":
        keys = read_newdev(newdev, "development.annotations.json")
        for item in read_newdev(newdev, "development.json"):
            row = {k: v for k, v in item.items() if k in panels.FIELDS}
            yield row, {**keys[row["id"]], "truth": item["truth"]}
    else:
        yield from panels.cases(panel, panels.RESERVE)


def batches(newdev, selected=ALL):
    seen = set()
    for panel in selected:
        items = []
        for row, _ in cases(panel, newdev):
            if row["id"] in seen:
                raise ValueError("Duplicate assessment")
            seen.add(row["id"])
            items.append(row)
        for start in range(0, len(items), 64):
            yield panel, start, items[start:start + 64]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, default=HERE.parents[4] / "backend")
    cli.add_argument("--revision", required=True)
    cli.add_argument("--newdev", type=Path, default=NEWDEV)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--part", choices=("main", "stress", "all"), default="all")
    args = cli.parse_args()
    selected = {"main": ALL[:-1], "stress": ("stress",), "all": ALL}[args.part]
    replay.batches = lambda newdev: batches(newdev, selected)
    inputs = {**panels.DIGEST, **{"newdev/" + k: v for k, v in DIGEST.items() if k != "constraint-stress.json"}}
    if args.part == "stress":
        inputs = {}
    if args.part != "main":
        inputs["constraint-stress.json"] = DIGEST["constraint-stress.json"]
    replay.DIGEST = inputs
    replay.replay(args.backend, args.revision, args.newdev, args.out)
