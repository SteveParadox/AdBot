"""Exercise the sealed follow-up panel at the ordinary post-capture publication boundary."""
import asyncio
import csv
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from subjects import inspect, start  # noqa: E402


async def run():
    with (HERE / "owners.tsv").open(encoding="utf-8") as handle:
        questions = list(csv.DictReader(handle, delimiter="\t"))
    results = []
    for row in questions:
        response = await inspect(row["subject"], row["actor"], row["pattern"], row["measure"])
        results.append({"test": row["id"], **response})
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-owner-") as directory:
        engine = start(directory)
        try:
            asyncio.run(run())
        finally:
            engine.dispose()
