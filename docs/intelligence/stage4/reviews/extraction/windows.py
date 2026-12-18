"""Time the actual capture-window loop with in-memory input and a recording storage boundary."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import sys
from time import thread_time_ns
from types import SimpleNamespace
from unittest.mock import patch


async def measure(tree):
    os.environ.update(
        ADBOT_API_KEYS=secrets.token_hex(32), ADBOT_AI_PROVIDER="disabled", ADBOT_DATABASE_URL="sqlite:///:memory:"
    )
    sys.path.insert(0, str(Path(tree).resolve() / "backend"))
    from app.extraction import service
    from app.extraction.schemas import SchemaDefinition, DatasetOptions

    schema = SchemaDefinition.model_validate({
        "name": "Window", "record_selector": "article", "identity_fields": ["url"],
        "fields": {
            "name": {"selector": "h2", "required": True},
            "price": {"type": "currency", "selector": ".price"},
            "url": {"type": "url", "selector": "a", "attribute": "href", "required": True},
        },
    }).model_dump()
    options = DatasetOptions().model_dump()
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

    elapsed = []
    with patch.object(service, "capture", capture), patch.object(service, "database_call", store):
        for step in range(-1, 30):
            start = max(step, 0) % 10 * 100
            batch = rows[start:start + 100]
            records.clear()
            t0 = thread_time_ns()
            await service.capture_windows(runner, page, schema, options, True)
            duration = thread_time_ns() - t0
            if step >= 0:
                elapsed.append(duration)
            for source, record in zip(batch, records, strict=True):
                expected = {"name": source["name"], "price": "1234.50",
                            "url": "https://example.test" + source["url"].split("#")[0]}
                if record["validation_status"] != "valid" or record["data"] != expected:
                    raise ValueError("Incorrect normalized field")
            if len({r["identity"] for r in records}) != len(batch):
                raise ValueError("Duplicate identity within window")
    return {"unique_inputs": len(rows), "repetitions": 3, "batch": 100, "cpu_ns": elapsed}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(measure(sys.argv[1]))))
