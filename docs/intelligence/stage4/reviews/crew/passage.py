"""Does embedding a literal comparison in a multi-sentence paragraph change its treatment?"""
import asyncio
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from literal import run, start  # noqa: E402

FORMATS = {
    "clean": "{}",
    "before": "Normal retail prices apply. {}",
    "after": "{} See the current catalog for details.",
    "both": "Our price comparison follows. {} All prices include tax.",
}


async def main():
    rows = []
    for placement, template in FORMATS.items():
        text = template.format("Iris is cheaper than Reed.")
        for valid, amount in ((True, 8), (False, 18)):
            case = placement, text, f"Iris costs €{amount}.", "Reed costs €10.", valid
            rows.append(await run(case, False))
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-passage-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
