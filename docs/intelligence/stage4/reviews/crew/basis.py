"""A price quote must address the interval stated in the objective."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from formats import entry, inspect, start  # noqa: E402


async def trial(layout, requested, observed):
    amount = "€43 per " + observed
    question = "What is the " + {"month": "monthly", "year": "annual"}[requested] + " price of River Trial?"
    answer = await inspect(layout, "none", amount, "River Trial", False,
                           supplied={"a": entry("a", layout, amount)}, question=question)
    return {"requested": requested, "observed": observed, **answer}


async def main():
    periods = ("month", "year")
    rows = [await trial(layout, requested, observed) for layout in ("vertical", "horizontal", "field", "prose")
            for requested in periods for observed in periods]
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-basis-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
