"""Strip embeddings from raw diagnostic outputs and independently check the frozen grades."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median

import numpy as np

from data import HERE, digest, metadata, projection
from study import ASSETS, LABELS, PENALTIES, grade

PANELS = ("general", "supplement")
TRIALS = {"first": list(ASSETS)[:2], "three": list(ASSETS), "extended": list(ASSETS)}


def dump(path, data):
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")


def extract(source, target):
    for panel in PANELS:
        for mode, asset in ASSETS.items():
            name = f"frozen-{panel}-{mode}"
            with np.load(source / f"{name}.npz", allow_pickle=False) as values:
                assert asset == values["asset"].item()
                assert mode == values["mode"].item() and panel == values["part"].item()
                receipt = {k: values[k].tolist() for k in (
                    "asset", "mode", "part", "digest", "indices", "unavailable", "usage", "load_ms", "logits"
                )}
                receipt["representations"] = {
                    k: [values[k].dtype.str, list(values[k].shape), sha256(values[k].tobytes()).hexdigest()]
                    for k in ("pool", "head")
                }
                dump(target / f"{name}.json", receipt)


def check_costs(root):
    costs = {}
    for panel in PANELS:
        inputs = projection(panel)
        for mode, asset in ASSETS.items():
            name = f"frozen-{panel}-{mode}"
            data = json.loads((root / f"{name}.json").read_text())
            assert (data["mode"], data["part"], data["asset"]) == (mode, panel, asset)
            assert data["digest"] == digest(inputs)
            assert sorted(data["indices"] + data["unavailable"]) == list(range(len(inputs)))
            n = len(data["indices"])
            assert len(data["logits"]) == len(data["usage"]) == n
            assert all(1 <= tok <= 160 and wall > 0 and cpu > 0 for tok, wall, cpu in data["usage"])
            assert all(row and all(map(math.isfinite, row)) for row in data["logits"])
            latencies = sorted(w for t, w, c in data["usage"])
            costs[name] = {
                "input_digest": data["digest"], "attempted": len(inputs), "unavailable": len(inputs) - n,
                "load_wall_cpu_ms": data["load_ms"], "tokens_wall_cpu_us": list(map(sum, zip(*data["usage"]))),
                "median_us": median(latencies), "p95_us": latencies[math.ceil(.95*n) - 1],
            }
    return costs


def check(root):
    costs = check_costs(root)
    info = [row for part in PANELS for row in metadata(part)]
    assert len({r["id"] for r in info}) == len(info)
    count = 0
    for version, modes in TRIALS.items():
        report = json.loads((root / f"{version}.json").read_text())
        assert tuple(report["labels"]) == tuple(LABELS) and tuple(report["penalties"]) == PENALTIES
        panels = PANELS if version == "extended" else PANELS[:1]
        assert report["costs"] == {f"frozen-{p}-{m}": costs[f"frozen-{p}-{m}"] for p in panels for m in modes}
        sets = {"short_to_long": "long", "short_to_controls": "controls", "long_catalogs": "long"}
        if version == "extended":
            sets.update(short_to_supplement="supplement", supplement_to_long="long", short_supplement_to_long="long")
        assert sets.keys() == report["experiments"].keys()
        arms = {f"{m}.{k}" for m in [*modes, "all"] for k in ("logits", "head", "pool")} | {"all.pooled_and_scores"}
        for experiment, expected in sets.items():
            results = report["experiments"][experiment]
            mask = np.array([
                r["panel"] == expected if expected != "controls" else
                (not r["train"] and r["panel"] not in {"long", "supplement"}) for r in info
            ])
            assert [r["id"] for r, use in zip(info, mask, strict=True) if use] == results["ids"]
            assert arms == results["results"].keys()
            for series in results["results"].values():
                assert len(series) == len(PENALTIES)
                for trial in series:
                    answers = np.array(list(map(int, trial["predictions"])))
                    assert set(answers) <= {0, 1, 2}
                    assert grade(info, mask, answers) == trial
                    count += 1
    print(f"Verified {len(costs)} inference receipts and {count} readout evaluations")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--directory", type=Path, default=HERE / "raw")
    cli.add_argument("--extract", type=Path)
    args = cli.parse_args()
    if args.extract:
        extract(args.extract, args.directory)
    check(args.directory)
