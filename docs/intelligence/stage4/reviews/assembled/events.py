"""Apply the original favorable decision adapter to a separate, pre-labelled panel."""

import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "architecture-audit"))
from imperative_coverage import revision, trial  # noqa: E402

PIN = "92e0d49dd42ac0ae028a050c7bba1ab5e40131ec5dc7fcb9450efeb06ded64a4"


def cases():
    data = (HERE / "events.json").read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Different supplement")
    for group, question, yes, no in json.loads(data):
        yield group, question, yes, True
        yield group, question, no, False


def run():
    rows = []
    for group, question, quote, expected in cases():
        started = perf_counter()
        row = asyncio.run(trial(question, quote, expected, include_research=True))
        rows.append(
            dict(row, group=group, wall_ms=round((perf_counter() - started) * 1000, 2))
        )
    return {"panel": PIN, "revision": revision, "rows": rows}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
