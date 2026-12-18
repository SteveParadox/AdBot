"""After-disclosure conjunction checks. Retain the original merchant projection."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import Request  # noqa: E402
from merchant_trace import SAME, TWO, trace  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

REQUESTS = [
    Request("J01", "Find two hygrometers under $50 each excluding items sold by Harbor Science and Fern Laboratory.", TWO),
    Request("J02", "Find two hygrometers under $50 each excluding items sold by Foss Retail and Fern Laboratory.", TWO),
    Request("J03", "Find two hygrometers under $50 each excluding items sold by Harbor Science and items listed by Foss Retail.", TWO),
    Request("J04", "Find two hygrometers under $50 each excluding items sold by Harbor Science and excluding items listed by Sundew Shop.", TWO),
    Request("J05", "Find two hygrometers under $50 each excluding items sold by Fern Laboratory or Foss Retail.", TWO),
    Request("J06", "Find two hygrometers made by Tundra and not sold by Harbor Science under $50 each.", TWO),
    Request("J07", "Find a Tundra Vale hygrometer sold by Harbor Science and not sold by Fern Laboratory under $50.", SAME),
    Request("J08", "Find two in-stock hygrometers under $50 each and not sold by Harbor Science.", TWO),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=None)
    run.CASES = REQUESTS
    run.run_case = trace
    run.model_reply = records.with_records
    run.main(parser.parse_args())
