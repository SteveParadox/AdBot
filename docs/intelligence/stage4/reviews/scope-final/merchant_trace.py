"""Public diagnostic using existing two-page catalogs and the original research worker."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES, Request  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

CATALOGS = {case.code: case.listings for case in CASES}
TWO = CATALOGS["S01"]
SAME = CATALOGS["S05"]
REQUESTS = [
    Request("P01", "Find a Tundra Vale hygrometer sold by Harbor Science under $50.", SAME),
    Request("P02", "Find a Tundra Vale hygrometer sold by Foss Retail under $50.", SAME),
    Request("P03", "Find a Tundra Vale hygrometer under $50 excluding items sold by Fern Laboratory.", SAME),
    Request("P04", "Find two hygrometers under $50 each excluding items sold by Foss Retail.", TWO),
    Request("P05", "Find two hygrometers under $50 each excluding items sold by Harbor Science.", TWO),
    Request("P06", "Find two hygrometers under $50 each not sold by Foss Retail.", TWO),
    Request("P07", "Find two hygrometers under $50 each except those offered by Fern Laboratory.", TWO),
    Request("P08", "Find a Tundra Vale hygrometer sold by Harbor Science under $50 excluding items sold by Harbor Science.", SAME),
]
execute = run.run_case


async def trace(case):
    from app.research.shopping_request import purchase_request

    parsed = purchase_request(case.question)
    observed = await execute(case)
    return {**observed, "submitted": case.question, "sellers": [p.seller for p in case.listings],
            "parsed_subject": list(parsed.subject), "criteria": list(parsed.criteria.describe()),
            "retained_scope": parsed.inventory_scope(), "unresolved_scope": parsed.unresolved}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=None)
    run.CASES = REQUESTS
    run.run_case = trace
    run.model_reply = records.with_records
    run.main(parser.parse_args())
