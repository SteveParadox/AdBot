"""Check whether a complete answer can lose the predicate in a restrictive heading."""

import asyncio
from copy import deepcopy
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent.parent / "release40"))
from sensitivity import ITEMS, SOURCE, agent, objective, offer, structured  # noqa: E402

PIN = "58c1083de8effc41617a12b64ce37d95037aa95a084c8b3ce8d4da6061448c0c"


async def render(header, answer):
    from app.agent.claim_review import completion_digest, publishable
    from app.agent.directory import DirectoryCollection, directory_result
    from app.security import Policy

    item = ITEMS[0]
    entity = "semantic:" + item + "s"
    rows = []
    for name in ("Pico", "Vale"):
        passage = offer(name, item) + (f" {header}: {answer}" if name == "Pico" else "")
        rows.append(dict(name=name, category="", href=SOURCE + "/" + name, description=passage,
                         quote=f"{name} {passage}", topics=[], truncated=False, classification_conflict=False))
    batch = dict(rows=rows, kind="tools", total=2, filtered=False, truncated=False, busy=False, forward_enabled=0)
    state = {}
    catalog = DirectoryCollection(entity, state, objective=objective(item))
    catalog.advance({"url": SOURCE, "elements": [], "directory": batch}, 1, Policy(["catalog.example.test"]))
    await agent(item, {"directory": state}).classify_directory(catalog, None)
    result = directory_result(state, catalog.blocker())
    memory = {"planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}},
              "directory": deepcopy(state), "completion_digest": completion_digest(result)}
    resumed = DirectoryCollection(entity, memory["directory"], objective=objective(item))
    replay = directory_result(resumed.state, resumed.blocker())
    assert completion_digest(replay) == completion_digest(result)
    names = [row["name"] for row in replay["directory"]["records"]]
    assert "Vale" in names
    table = await structured(item, header, answer)
    assert table["comparison"] == "match" and not table["calls"]
    return {"directory_match": "Pico" in names, "publication": publishable(replay, memory, require_receipt=True),
            "structured": table["decision"]}


async def main(backend):
    sys.path.insert(0, str(backend.resolve()))
    os.environ.update(ADBOT_ENVIRONMENT="development", ADBOT_API_KEYS=os.urandom(32).hex(),
                      ADBOT_AI_PROVIDER="disabled", ADBOT_AI_FALLBACK_PROVIDER="disabled",
                      ADBOT_MEMORY_EMBEDDING_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite+pysqlite:///:memory:",
                      ADBOT_OFFLINE_SEMANTICS="disabled")
    raw = (HERE / "referents.tsv").read_bytes()
    assert sha256(raw).hexdigest() == PIN
    results = []
    for row in csv.DictReader(raw.decode().splitlines(), delimiter="\t"):
        outcome = await render(row["header"], row["answer"])
        results.append({"answer": row["answer"], "expected": bool(int(row["permit"])), **outcome})
    revision = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    print(json.dumps({"revision": revision, "pin": PIN, "controls": results}, indent=2))


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
