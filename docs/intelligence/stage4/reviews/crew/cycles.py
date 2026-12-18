"""The same owner may have both monthly and annual rows with the same price label."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from formats import entry, inspect, start  # noqa: E402


async def compare(layout, other, amount, conflict):
    left = entry("a", layout, "€18/month")
    right = entry("b", other, amount)
    return await inspect(layout, other, amount, "River Trial", conflict,
                         supplied={"a": left, "b": right}, question="What is the monthly price of River Trial?")


async def main():
    rows = [await compare(layout, other, amount, conflict)
            for layout in ("vertical", "horizontal")
            for other in ("vertical", "horizontal", "field", "prose")
            for amount, conflict in (("€18 per month", False), ("€63 per month", True), ("€63 per year", False))]
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-cycles-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
