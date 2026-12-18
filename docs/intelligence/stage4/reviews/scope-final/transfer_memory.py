"""Disclosed transfer probes for the stale pre-order and condition statements."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "transfer")]
from evaluate import RECORDS  # noqa: E402
import memory_probe  # noqa: E402
import run  # noqa: E402

FOLLOWUP = {
    "T09": "Find available Orchid Cairn seed dispensers in stock.",
    "T11": "Find a refurbished Mistral Zenith flash meter.",
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    memory_probe.SUBSEQUENT.update(FOLLOWUP)
    run.CASES = [replace(case, code=f"{case.code}-{size}") for case in RECORDS
                 if case.code in FOLLOWUP for size in (600, 1800)]
    run.run_case = memory_probe.pair
    run.main(parser.parse_args())
