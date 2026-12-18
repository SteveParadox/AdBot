"""Run author-written contrast cases via the original bounded replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DIGEST = {
    "contrasts": "7fb0901befb14e560b02c3b50e60d4659e3367fb4429e6800de28e3aee9fec8f",
    "variations": "0a598276092fe6993f40fc3772fff1836feef5ba0ebb18d3b4b9cea704b3b2bc",
}


def cases(dataset="contrasts"):
    raw = (HERE / f"{dataset}.json").read_bytes()
    if sha256(raw).hexdigest() != DIGEST[dataset]:
        raise ValueError("Changed authored controls")
    panel = "attachment" if dataset == "contrasts" else dataset
    for index, catalog in enumerate(json.loads(raw)):
        subject = catalog["subject"]
        for n, (truth, name, description) in enumerate(catalog["rows"]):
            key = sha256(f"{panel}/{index}/{n}".encode()).hexdigest()[:24]
            item = {"id": key, "name": name, "description": description, "operation": "semantic",
                    "objective": f"Find {subject}.", "subject": subject}
            yield item, {"truth": truth, "stratum": panel, "task": str(index), "catalog": str(index)}


def batches(dataset):
    data = [item for item, _ in cases(dataset)]
    yield "attachment" if dataset == "contrasts" else dataset, 0, data


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--dataset", choices=tuple(DIGEST), default="contrasts")
    args = cli.parse_args()
    sys.path.insert(0, str(HERE.parent / "calibration-v3"))
    import replay

    replay.batches = batches
    replay.DIGEST = {f"{args.dataset}.json": DIGEST[args.dataset]}
    replay.replay(args.backend, args.revision, args.dataset, args.out)
