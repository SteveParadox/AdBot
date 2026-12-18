"""Measure the coverage cost of resolving the same pronouns under positive and adverse headings."""

import asyncio
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "recheck"))
from referents import ITEMS, render  # noqa: E402


async def run(backend):
    sys.path.insert(0, str(backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="disabled")
    controls = HERE.parents[2] / "release40" / "conditions.tsv"
    cases = {r["id"]: r for r in csv.DictReader(controls.read_text().splitlines(), delimiter="\t")}
    table = HERE.parent / "recheck" / "referents.tsv"
    replies = [r["answer"] for r in csv.DictReader(table.read_text().splitlines(), delimiter="\t")]
    rows = []
    for key in ("01", "05", "07", "11"):
        heading = cases[key]["header"].format(item=ITEMS[0])
        for reply in replies[2:5]:
            decision = await render(heading, reply)
            rows.append({"header": heading, "answer": reply, "positive_heading": key != "11", **decision})
    revision = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    print(json.dumps({"revision": revision, "controls": rows}, indent=2))


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1])))
