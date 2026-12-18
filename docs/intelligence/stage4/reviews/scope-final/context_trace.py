"""Read-only inspection of the existing S40 preparation and budget follow-up."""
import argparse
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402
import run  # noqa: E402

execute = run.run_case


async def inspect(case):
    batches = []

    def observe(payload):
        if payload["purpose"] == "research_synthesis":
            assert payload["question"] in {case.question, case.initial}
            hints = payload.get("long_term_hints_untrusted", [])
            locations = {}
            for listing in case.listings:
                target = listing.name.casefold()
                locations[listing.name] = {
                    "research_hints": any(target in row["content"].casefold() and row["kind"] == "research"
                                          for row in hints),
                    "prior_answer": target in payload.get("prior_answer_untrusted", "").casefold(),
                    "prior_names": target in [n.casefold() for n in payload.get("prior_product_names_untrusted", [])],
                    "context": target in payload.get("context", "").casefold(),
                    "current_quotes": any(target in row["quote"].casefold() for row in payload["evidence"]),
                }
            batches.append({
                "phase": "budget" if payload["question"] == case.question else "preparation",
                "hints": len(hints),
                "all_hints_warned": all(bool(h.get("warning")) for h in hints),
                "name_locations": locations,
            })
        return records.with_records(payload)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "model_reply", observe)
        result = await execute(case)
    assert {r["phase"] for r in batches} == {"preparation", "budget"}
    return {**result, "transmission_trace": batches}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.set_defaults(only=["S40"])
    run.run_case = inspect
    run.main(parser.parse_args())
