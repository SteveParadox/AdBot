"""A literal measurement still needs a relevant unit and a positive value assertion."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subjects import inspect, start  # noqa: E402

ATTRIBUTES = {
    "weight": ("35 kg", "35 cm"),
    "mass": ("350 g", "350 m"),
    "height": ("140 cm", "140 g"),
    "width": ("0.8 m", "€35"),
    "length": ("12 mm", "12 kg"),
    "depth": ("45 cm", "45 kg"),
    "price": ("€35", "35 m"),
}


async def main():
    rows = []
    for key, (correct, mismatch) in ATTRIBUTES.items():
        for relation, amount in (("valid", correct), ("incompatible", mismatch), ("negative", "not " + correct)):
            text = f"The {key} of {{}} is {amount}."
            verdict = await inspect("Oak Gate", "Oak Gate", text, key)
            rows.append({"attribute": key, "relation": relation, **verdict})
    print(json.dumps(rows, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-units-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
