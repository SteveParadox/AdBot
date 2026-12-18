"""Cross two already published controls without altering either scored snapshot."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "cross")]
from evaluate import RECORDS  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

request = next(r for r in RECORDS if r.code == "X16")
catalog = next(r for r in run.CASES if r.code == "S05")
execute = run.run_case


async def trace(case):
    from app.research.shopping_request import purchase_request

    parsed = purchase_request(case.question)
    observed = await execute(case)
    return {**observed, "submitted": case.question, "categories": [p.category for p in case.listings],
            "parsed_subject": list(parsed.subject), "same_product": parsed.same_product,
            "retained_scope": parsed.inventory_scope(), "unresolved_scope": parsed.unresolved}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=None)
    run.CASES = [replace(request, listings=catalog.listings, code="X16-S05")]
    run.run_case = trace
    run.model_reply = records.with_records
    run.main(parser.parse_args())
