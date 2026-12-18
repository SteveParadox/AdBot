"""Run author-written contrast cases via the original bounded replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DIGEST = "7fb0901befb14e560b02c3b50e60d4659e3367fb4429e6800de28e3aee9fec8f"


def cases():
    raw = (HERE / "contrasts.json").read_bytes()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Changed authored controls")
    for index, catalog in enumerate(json.loads(raw)):
        subject = catalog["subject"]
        for n, (truth, name, description) in enumerate(catalog["rows"]):
            key = sha256(f"attachment/{index}/{n}".encode()).hexdigest()[:24]
            item = {"id": key, "name": name, "description": description, "operation": "semantic",
                    "objective": f"Find {subject}.", "subject": subject}
            yield item, {"truth": truth, "stratum": "attachment", "task": str(index), "catalog": str(index)}


def batches(_):
    data = [item for item, _ in cases()]
    yield "attachment", 0, data


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--backend", type=Path, required=True)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    sys.path.insert(0, str(HERE.parent / "calibration-v3"))
    import replay

    replay.batches = batches
    replay.DIGEST = {"contrasts.json": DIGEST}
    replay.replay(args.backend, args.revision, None, args.out)
