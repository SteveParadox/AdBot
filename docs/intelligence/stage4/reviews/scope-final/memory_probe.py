"""Diagnostic after disclosure. Check whether stale offer wording reaches a new task."""

import argparse
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402
import run  # noqa: E402

SUBSEQUENT = {
    "S01": "Find Tundra Dune hygrometers sold by Foss Retail.",
    "S22": "Find a used Redwood Darter aquarium pump in stock.",
    "S27": "Find a Selva April pocket radio in stock.",
    "S32": "Find out what the Orris Beacon hand blender costs.",
    "S33": "Find out what the Orris Beacon hand blender costs.",
    "S34": "Find out what the Orris Beacon hand blender costs.",
    "S47": "Find out what the Orris Beacon hand blender costs.",
}


async def pair(case):
    from conftest import client, database
    from app.config import settings

    code, size = case.code.split("-")
    outgoing = []

    def audit(payload):
        if payload["purpose"] == "research_synthesis":
            outgoing.append([
                {"text": item["content"], "kind": item["kind"], "untrusted": bool(item.get("warning"))}
                for item in payload.get("long_term_hints_untrusted", [])
            ])
        return records.with_records(payload)

    with (pytest.MonkeyPatch.context() as patch, contextmanager(database.__wrapped__)(),
          contextmanager(client.__wrapped__)() as app):
        run.configure(patch)
        patch.setattr(settings(), "memory_context_tokens", int(size))
        patch.setattr(settings(), "research_cache_seconds", 0)
        patch.setattr(run, "model_reply", audit)
        first, session = await run.submit(app, case, case.question)
        assert not any(outgoing)
        outgoing.clear()
        later = replace(case, listings=tuple(replace(item, prose="") for item in case.listings))
        second, other = await run.submit(app, later, SUBSEQUENT[code])
        assert session != other
        return {**second, "first": first, "context_limit": int(size), "outgoing_history": outgoing}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    run.CASES = [replace(case, code=f"{case.code}-{size}")
                 for case in run.CASES if case.code in SUBSEQUENT for size in (600, 1800)]
    run.run_case = pair
    run.main(parser.parse_args())
