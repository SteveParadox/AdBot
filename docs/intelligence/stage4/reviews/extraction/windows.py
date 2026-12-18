"""Time the actual capture-window loop with in-memory input and a recording storage boundary."""

import asyncio
from importlib import import_module, util
from itertools import permutations
import json
import os
from pathlib import Path
import secrets
import sys
from time import thread_time_ns
from types import SimpleNamespace
from unittest.mock import patch


async def samples(name, tree, count):
    # Load separate packages so no arm imports another arm's implementation.
    path = Path(tree).resolve() / "backend" / "app" / "__init__.py"
    package = util.spec_from_file_location(name, path)
    module = util.module_from_spec(package)
    sys.modules[name] = module
    package.loader.exec_module(module)
    service = import_module(name + ".extraction.service")
    schemas = import_module(name + ".extraction.schemas")

    schema = schemas.SchemaDefinition.model_validate({
        "name": "Window", "record_selector": "article", "identity_fields": ["url"],
        "fields": {
            "name": {"selector": "h2", "required": True},
            "price": {"type": "currency", "selector": ".price"},
            "url": {"type": "url", "selector": "a", "attribute": "href", "required": True},
        },
    }).model_dump()
    options = schemas.DatasetOptions().model_dump()
    runner = SimpleNamespace(id="fixture", token=None, gate=asyncio.Event())
    runner.gate.set()
    page = SimpleNamespace(url="https://example.test/list")
    rows = [
        {"name": f"Public item {i}", "price": "$1,234.50",
         "url": f"/item/{i}" + ("?sort=asc&colour=gold#details" if i % 2 else "")}
        for i in range(1000)
    ]
    records = []

    async def capture(*args):
        return {"text": "", "records": [r.copy() for r in batch], "truncated": False}

    async def store(fn, job_id, token, source, observed, truncated, **kwargs):
        if fn is not service.save_page or source != page.url or truncated or kwargs.get("private_count"):
            raise ValueError("Unexpected storage call")
        records.extend(observed)

    with patch.object(service, "capture", capture), patch.object(service, "database_call", store):
        for step in range(-1, count):
            start = max(step, 0) % 10 * 100
            batch = rows[start:start + 100]
            records.clear()
            t0 = thread_time_ns()
            await service.capture_windows(runner, page, schema, options, True)
            duration = thread_time_ns() - t0
            for source, record in zip(batch, records, strict=True):
                expected = {"name": source["name"], "price": "1234.50",
                            "url": "https://example.test" + source["url"].split("#")[0]}
                if record["validation_status"] != "valid" or record["data"] != expected:
                    raise ValueError("Incorrect normalized field")
            if len({r["identity"] for r in records}) != len(batch):
                raise ValueError("Duplicate identity within window")
            if step >= 0:
                yield duration


async def measure(trees):
    os.environ.update(
        ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite:///:memory:"
    )
    if len(trees) == 1:
        times = [n async for n in samples("app", trees[0], 30)]
        return {"unique_inputs": 1000, "repetitions": 3, "batch": 100, "cpu_ns": times}
    arms = ("before", "after", "batch")
    streams = {arm: samples(arm, path, 60) for arm, path in zip(arms, trees, strict=True)}
    trials = []
    try:
        for order in list(permutations(arms)) * 10:
            trial = {arm: await anext(streams[arm]) for arm in order}
            trials.append({"order": list(order), **trial})
    finally:
        for stream in streams.values():
            await stream.aclose()
    return {"unique_inputs": 1000, "repetitions": 6, "batch": 100, "cpu_ns": trials}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(measure(sys.argv[1:]))))
