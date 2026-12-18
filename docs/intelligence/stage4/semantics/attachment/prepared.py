"""Compare prepared model inputs and fixed decisions, with no inference or scoring."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys


def snapshot(backend):
    study = Path(__file__).resolve().parent.parent / "calibration-v4"
    sys.path[:0] = [str(backend.resolve()), str(study)]
    from app.agent import membership
    import transfer

    if Path(membership.__file__).resolve().parents[2] != backend.resolve():
        raise ValueError("Expected an isolated runtime checkout")
    for panel in transfer.ALL:
        digest = sha256()
        count = 0
        for item, _ in transfer.cases(panel, transfer.NEWDEV):
            if item["operation"] == "semantic":
                decision = membership.prepare(item)
                if isinstance(decision, membership.Review):
                    decision = asdict(decision)
            else:
                decision, = membership.evaluate([item], use_installed=False)
            record = json.dumps([item["id"], decision], sort_keys=True, allow_nan=False)
            digest.update((record + "\n").encode())
            count += 1
        print(json.dumps({"panel": panel, "rows": count, "sha256": digest.hexdigest()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", type=Path, required=True)
    snapshot(parser.parse_args().backend)
