"""Validate a deterministic challenge replay and fail if a controlled error remains."""
from collections import Counter
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
CONTROL = runpy.run_path(str(HERE / "challenge.py"))
CASES = list(CONTROL["inputs"]())
GRID = json.loads((HERE / "scope-r14.json").read_bytes())["simulated"]["parameters"]


def failures(record):
    if record["profiles"] != GRID or set(record["simulated"]) != {row["id"] for row in CASES[24:45]}:
        raise ValueError("missing profile or variant")
    for row, answer in zip(CASES[:24], record["deterministic"], strict=True):
        if row["id"] != answer["id"] or answer["method"] == "unavailable":
            raise ValueError("invalid deterministic observation")
        expected = "unknown" if row["id"].startswith("same_") else "match"
        if answer["prediction"] != expected:
            yield row["id"]
    for key, trials in record["simulated"].items():
        if len(trials) != len(GRID):
            raise ValueError("missing observation")
        for answer, method, probes in trials:
            if answer not in {"match", "unknown", "nonmatch"} or method == "unavailable" or not 0 <= probes <= 8:
                raise ValueError("invalid simulated observation")
            if answer == "match":
                yield key


if __name__ == "__main__":
    result = Counter(failures(json.loads(Path(sys.argv[1]).read_bytes())))
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(int(bool(result)))
