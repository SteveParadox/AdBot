"""Run independently authored typed qualifier controls on a frozen checkout."""

import argparse
import asyncio
from copy import deepcopy
import csv
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, time


HERE = Path(__file__).resolve().parent
PIN = "937aa960a06ce260ba2ae53a8e34b660e35bbd490e47544865db46e1ca69765b"
ITEMS = ("pressure gauge", "digital balance", "ceramic oven", "cold storage unit")
SOURCE = "https://catalog.example.test/tools"


def controls():
    raw = (HERE / "conditions.tsv").read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("The frozen controls changed")
    return list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))


def objective(item):
    return f"List all {item}s."


def offer(name, item):
    return f"{name} is a {item}."


def agent(item, memory):
    from app.agent.runner import AgentRunner

    async def checkpoint(_):
        return None

    runner = AgentRunner.__new__(AgentRunner)
    runner.objective = objective(item)
    runner.controller = None
    runner.checkpoint = checkpoint
    runner.memory = memory
    runner.options = {}
    runner.deadline = time() + 120
    return runner


def table(item, header, value):
    def row(name, note):
        return {"segments": [{"label": "Name", "value": name},
                             {"label": "Description", "value": offer(name, item)},
                             {"label": header, "value": note}]}

    comparison = "No" if header.endswith((" sold separately", "only")) else (
        "Yes" if header.endswith((" included", " valid")) else "Correct")
    return {"label": "Tools", "kind": "row", "truncated": False, "observed_count": 2,
            "context": ["2 tools"], "records": [row("Pico", value), row("Vale", comparison)]}


async def structured(item, header, value):
    from app.agent.capture_review import capture_proof
    from app.agent.structure import RecordCapture, add_capture, capture_digest, capture_intact

    group = table(item, header, value)
    proposal = RecordCapture(group=1, fields=[dict(name="Name", position=1)], identity=1,
                             total_quote=group["context"][0], exhaustive=True)
    state = add_capture({}, group, proposal, {"url": SOURCE}, 1, max_rows=10, max_bytes=50000,
                        exhaustive=True, enumeration=True)
    proof = capture_proof(group, state, SOURCE, 1, [], 50000)
    state["capture_digest"] = capture_digest(objective(item), state, [proof])
    assert capture_intact(objective(item), state, [proof])
    assert [header, value] in state["records"]["Pico"]["observed_columns"]
    runner = agent(item, {"structured_capture": state, "evidence": [proof]})
    reason = None
    try:
        await runner.classify_structured(state)
    except ValueError as exc:
        reason = str(exc)
    assert capture_intact(objective(item), state, [proof])
    return {
        "decision": state["records"]["Pico"]["classification"],
        "comparison": state["records"]["Vale"]["classification"],
        "refused": reason,
        "calls": state["classification_calls"],
        "usage": runner.memory.get("offline_semantics"),
    }


def cards(item, header, value):
    parts = ["<main><h1>Tools</h1><p>2 tools</p>"]
    for name in ("Pico", "Vale"):
        extra = f"<p>{escape(header)}: {escape(value)}</p>" if name == "Pico" else ""
        parts.append(f'<article><h2><a href="{SOURCE}/{name}">{name}</a></h2>'
                     f'<p>{escape(offer(name, item))}</p>{extra}</article>')
    return "".join(parts) + "</main>"


async def directory(page, item, header, value):
    from app.agent.claim_review import completion_digest, publishable
    from app.agent.directory import DirectoryCollection, READ_DIRECTORY, directory_result
    from app.agent.routing import directory_intent
    from app.security import Policy

    entity = directory_intent(objective(item), {})
    assert entity == "semantic:" + item + "s"
    await page.set_content(cards(item, header, value))
    batch = await page.evaluate(READ_DIRECTORY, {"subject": entity.removeprefix("semantic:")})
    assert batch["total"] == len(batch["rows"]) == 2
    assert f"{header}: {value}" in batch["rows"][0]["quote"]
    state = {}
    collection = DirectoryCollection(entity, state, objective=objective(item))
    collection.advance({"url": SOURCE, "directory": batch, "elements": []}, 1, Policy(["catalog.example.test"]))
    runner = agent(item, {"directory": state})
    await runner.classify_directory(collection, None)
    result = directory_result(state, collection.blocker())
    by_name = {row["name"]: row["classification"] for row in state["records"].values()}
    approved = any(row["name"] == "Pico" for row in result["directory"]["records"])
    assert approved == (by_name["Pico"] == "match")
    memory = {"planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}},
              "directory": deepcopy(state), "completion_digest": completion_digest(result)}
    resumed = DirectoryCollection(entity, memory["directory"], objective=objective(item))
    repeated = directory_result(resumed.state, resumed.blocker())
    assert completion_digest(repeated) == completion_digest(result)
    return {
        "decision": by_name["Pico"],
        "comparison": by_name["Vale"],
        "complete": result["verification"]["complete"],
        "publishable": publishable(repeated, memory, require_receipt=True),
        "usage": runner.memory.get("offline_semantics"),
    }


async def evaluate(backend, mode, arm):
    sys.path.insert(0, str(backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS=mode)
    from app.agent.offline_nli import installed
    from playwright.async_api import async_playwright

    assert mode == "disabled" or installed()
    results = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(offline=True)
        await page.route("**/*", lambda route: route.abort())
        for item in ITEMS:
            for entry in controls():
                header, value = entry["header"].format(item=item), entry["value"]
                start = perf_counter()
                data = (await directory(page, item, header, value) if arm == "directory"
                        else await structured(item, header, value))
                results.append({"item": item, "id": entry["id"], **data,
                                "wall_ms": round((perf_counter() - start) * 1000, 3)})
        await browser.close()
    revision = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    print(json.dumps({"revision": revision, "arm": arm, "mode": mode, "pin": PIN, "cases": results}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("mode", choices=("installed", "disabled"))
    parser.add_argument("arm", choices=("directory", "structured"))
    options = parser.parse_args()
    asyncio.run(evaluate(options.backend, options.mode, options.arm))
