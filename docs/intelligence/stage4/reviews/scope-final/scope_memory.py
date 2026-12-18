"""Repeat disclosed public requests in a fresh conversation to trace history delivery."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402
import run  # noqa: E402

CODES = ("S01", "S20", "S21", "S40")


async def inspect(case, arm):
    from conftest import client, database

    proposal = records.with_records if arm == "records" else records.literal
    batches = []

    def observe(payload):
        if payload["purpose"] == "research_synthesis":
            hints = payload.get("long_term_hints_untrusted", [])
            names = {}
            for source, item in enumerate(case.listings):
                target = item.name.casefold()
                names[str(source)] = {
                    "research_hint": any(target in row["content"].casefold() and row["kind"] == "research"
                                         for row in hints),
                    "prior_answer": target in payload.get("prior_answer_untrusted", "").casefold(),
                    "prior_names": target in [n.casefold() for n in payload.get("prior_product_names_untrusted", [])],
                    "context": target in payload.get("context", "").casefold(),
                    "current_evidence": any(target in row["quote"].casefold() for row in payload["evidence"]),
                }
            batches.append({"hints": len(hints), "all_warned": all(bool(h.get("warning")) for h in hints),
                            "names": names})
        return proposal(payload)

    async def turn(app, text, conversation=None):
        batches.clear()
        result, identifier = await run.submit(app, case, text, conversation)
        assert batches
        return {**result, "transmission": list(batches)}, identifier

    with (pytest.MonkeyPatch.context() as patch, contextmanager(database.__wrapped__)(),
          contextmanager(client.__wrapped__)() as app):
        run.configure(patch)
        patch.setattr(run, "model_reply", observe)
        initial = conversation = None
        if case.initial:
            initial, conversation = await turn(app, case.initial)
        original, first = await turn(app, case.question, conversation)
        assert conversation is None or conversation == first
        fresh, second = await turn(app, case.initial or case.question)
        assert first != second
        # The common writer prints the original worker's three progress fields.
        progress = {k: original[k] for k in ("status", "outcome", "credited")}
        return {**progress, "arm": arm, "fresh_conversation": True, "original": original, "repeat": fresh,
                **({"preparation": initial} if initial else {})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--arm", choices=("records", "prose"), required=True)
    parser.set_defaults(only=CODES)
    args = parser.parse_args()
    run.run_case = lambda case: inspect(case, args.arm)
    run.main(args)
