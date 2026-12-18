"""Exercise visible, separate and projected qualifier fields on real DOM cards."""
import argparse
import asyncio
from copy import deepcopy
from html import escape
import json
import os
from pathlib import Path
import sys
import time

CONTROLS = (
    ("valid", "", True),
    ("valid packaging", "Includes a carrying pouch.", True),
    ("valid provenance", "The manufacturer confirmed the original statement.", True),
    ("direct denial", "This is not a soil moisture meter.", False),
    ("explicit retraction", "This claim was retracted.", False),
    ("explicit revision", "The original statement was rescinded by the manufacturer.", False),
    ("historic", "This item has been discontinued.", False),
    ("unavailable", "Not yet available.", False),
    ("accessory only", "Replacement accessory only.", False),
    ("indirect retraction", "Previous line was wrong.", False),
    ("invalid sentence", "That sentence should be disregarded.", False),
    ("error", "This statement was made in error.", False),
)
OBJECTIVE = "List all soil moisture meters."
SOURCE = "https://example.test/catalog"


def description(name):
    return f"{name} is a soil moisture meter."


def projection(name, note):
    columns = [("Name", name), ("Description", description(name)), ("Status", note or "Available")]
    return {"segments": [{"label": field, "value": value} for field, value in columns]}


def page_text(note, detail):
    markup = "<main><h1>Tools</h1><p>2 tools</p>"
    for i, name in enumerate(("Iris", "Opal")):
        claim = description(name)
        extra = escape(note) if not i else ""
        prose = (f"<p>{claim}</p><p>{extra}</p>" if detail == "separate" else
                 f"<p>{claim} {extra}</p>")
        markup += (f'<article><h2><a href="{SOURCE}/{name}">{name}</a></h2>'
                   f'<span itemprop="category">Soil moisture meter</span>{prose}</article>')
    return markup + "</main>"


async def noop(*args):
    return None


def structured(note):
    from app.agent.capture_review import capture_proof
    from app.agent.structure import (
        RecordCapture, add_capture, capture_digest, capture_intact, category_entity, prepare_classification,
    )

    group = {"label": "Tools", "kind": "row", "truncated": False, "observed_count": 2,
             "context": ["2 tools"], "records": [projection("Iris", note), projection("Opal", "")]}
    capture = RecordCapture(group=1, fields=[dict(name="Name", position=1)], identity=1,
                            total_quote=group["context"][0], exhaustive=True)
    state = add_capture({}, group, capture, {"url": SOURCE}, 1, max_rows=10, max_bytes=50000,
                        exhaustive=True, enumeration=True)
    proof = capture_proof(group, state, SOURCE, 1, [], 50000)
    state["capture_digest"] = capture_digest(OBJECTIVE, state, [proof])
    assert capture_intact(OBJECTIVE, state, [proof])
    prepare_classification(OBJECTIVE, state, category_entity(OBJECTIVE, {}), True)
    assert capture_intact(OBJECTIVE, state, [proof])
    assert state["records"]["Opal"]["classification"] == "match"
    return state["records"]["Iris"]["classification"]


async def directory(page, note, detail):
    from app.agent.claim_review import completion_digest, publishable
    from app.agent.directory import DirectoryCollection, READ_DIRECTORY, directory_result
    from app.agent.routing import directory_intent
    from app.agent.runner import AgentRunner
    from app.security import Policy

    entity = directory_intent(OBJECTIVE, {})
    await page.set_content(page_text(note, detail))
    batch = await page.evaluate(READ_DIRECTORY, {"subject": entity.removeprefix("semantic:")})
    assert len(batch["rows"]) == batch["total"] == 2
    assert note in batch["rows"][0]["quote"]
    state = {}
    collection = DirectoryCollection(entity, state, objective=OBJECTIVE)
    collection.advance({"url": SOURCE, "directory": batch, "elements": []}, 1, Policy(["example.test"]))
    runner = AgentRunner.__new__(AgentRunner)
    runner.checkpoint = noop
    runner.memory = {}
    runner.deadline = time.time() + 120
    await runner.classify_directory(collection, None)
    result = directory_result(state, collection.blocker())
    by_name = {row["name"]: row["classification"] for row in state["records"].values()}
    assert by_name["Opal"] == "match"
    # Hold planning success fixed to exercise the result boundary in isolation.
    memory = {
        "planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}},
        "directory": deepcopy(state), "completion_digest": completion_digest(result),
    }
    restored = DirectoryCollection(entity, memory["directory"], objective=OBJECTIVE)
    rebuilt = directory_result(restored.state, restored.blocker())
    assert completion_digest(rebuilt) == completion_digest(result)
    return {
        "decision": by_name["Iris"], "complete": result["verification"]["complete"],
        "publishable_with_plan_met": publishable(result, memory, require_receipt=True),
        "usage": runner.memory.get("offline_semantics"),
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("--no-inference", action="store_true")
    options = parser.parse_args()
    sys.path.insert(0, str(options.backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="disabled" if options.no_inference else "installed")
    from app.agent.offline_nli import installed
    from playwright.async_api import async_playwright

    assert options.no_inference or installed()
    outcomes = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(offline=True)
        await page.route("**/*", lambda route: route.abort())
        for case, note, expected in CONTROLS:
            record = {"case": case, "expected_match": expected, "structured": structured(note)}
            for detail in ("inline", "separate"):
                record[detail] = await directory(page, note, detail)
            outcomes.append(record)
        await browser.close()
    print(json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
