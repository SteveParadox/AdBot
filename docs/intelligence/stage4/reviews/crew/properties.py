"""Transfer owner tests to non-price physical quantities."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subjects import inspect, start  # noqa: E402

PROPERTIES = {"height": "125 cm", "weight": "25 kg", "width": "0.8 m", "length": "140 cm"}
CONTRASTS = [("Field Stand", "Field Stand Extra"), ("Delta Light", "Light Delta"),
             ("Oak Gate", "Oak Side Gate"), ("Atlas", "Cover for Atlas")]


async def main():
    rows = [await inspect(subject, actor, f"The {key} of {{}} is {value}.", key)
            for subject, other in CONTRASTS for actor in (subject, other)
            for key, value in PROPERTIES.items()]
    print(json.dumps(rows, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-properties-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
