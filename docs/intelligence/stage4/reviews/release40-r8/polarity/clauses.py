"""Observe only the public clause placement controls. Grading is separate."""

import argparse
import asyncio
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "release40"))
from sensitivity import SOURCE, agent, directory, objective, table  # noqa: E402

PIN = "1d5a4120be19ed26989272981403f6e2b3aa5ea41e610a537ed1c73349a8cd9b"
ITEMS = ("pressure gauge", "camping tent")


def inputs():
    raw = (HERE / "roles.tsv").read_bytes()
    assert sha256(raw).hexdigest() == PIN
    return list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))


async def projected(item, header, value, comparator):
    from app.agent.capture_review import capture_proof
    from app.agent.structure import RecordCapture, add_capture, capture_digest, capture_intact

    group = table(item, header, value)
    group["records"][1]["segments"][-1]["value"] = comparator
    proposal = RecordCapture(group=1, fields=[dict(name="Name", position=1)], identity=1,
                             total_quote=group["context"][0], exhaustive=True)
    state = add_capture({}, group, proposal, {"url": SOURCE}, 1, max_rows=10, max_bytes=50000,
                        exhaustive=True, enumeration=True)
    proof = capture_proof(group, state, SOURCE, 1, [], 50000)
    goal = objective(item)
    state["capture_digest"] = capture_digest(goal, state, [proof])
    assert capture_intact(goal, state, [proof])
    assert [header, value] in state["records"]["Pico"]["observed_columns"]
    runner = agent(item, {"structured_capture": state, "evidence": [proof]})
    refused = None
    try:
        await runner.classify_structured(state)
    except ValueError as exc:
        refused = str(exc)
        if "could not be classified" not in refused:
            raise
    assert capture_intact(goal, state, [proof])
    return {"decision": state["records"]["Pico"]["classification"],
            "comparison": state["records"]["Vale"]["classification"], "refused": refused,
            "calls": state["classification_calls"], "usage": runner.memory.get("offline_semantics")}


async def run(backend):
    sys.path.insert(0, str(backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="installed")
    from app.agent.qualifiers import qualified_text
    from app.agent.offline_nli import installed
    from playwright.async_api import async_playwright

    assert installed()
    rows = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(offline=True)
        await page.route("**/*", lambda route: route.abort())
        for item in ITEMS:
            for entry in inputs():
                header, value, comparator = (entry[key].format(item=item) for key in ("header", "value", "compare"))
                card = await directory(page, item, header, value)
                typed = await projected(item, header, value, comparator)
                field = qualified_text(value, item + "s", header=header, name="Pico")
                rows.append({"item": item, "id": entry["id"], "typed_effect": field,
                             "directory": card, "structured": typed})
        await browser.close()
    revision = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    print(json.dumps({"revision": revision, "pin": PIN, "rows": rows}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    asyncio.run(run(parser.parse_args().backend))
