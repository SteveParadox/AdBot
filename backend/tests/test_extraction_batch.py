"""A browser observation must retain the schema active at capture admission."""

import asyncio
from types import SimpleNamespace

from app.extraction import service
from app.extraction.schemas import DatasetOptions
from test_extraction import definition


async def test_window_uses_admitted_normalization_for_every_row(monkeypatch):
    schema = definition()
    schema["fields"]["name"]["transformations"] = ["lower"]
    runner = SimpleNamespace(id="fixture", token=None, gate=asyncio.Event())
    runner.gate.set()
    page = SimpleNamespace(url="https://example.test/list")
    saved = []

    async def capture(*args):
        # A later change cannot retroactively reinterpret a collected batch.
        schema["fields"]["name"]["transformations"] = ["upper"]
        return {"text": "", "truncated": False, "records": [
            {"name": "First", "price": "$3", "product_url": "/one"},
            {"name": "Second", "price": "$4", "product_url": "/two"},
        ]}

    async def store(fn, job_id, token, source, records, truncated, **kwargs):
        assert fn is service.save_page and not truncated and not kwargs.get("private_count")
        saved.extend(records)

    monkeypatch.setattr(service, "capture", capture)
    monkeypatch.setattr(service, "database_call", store)
    assert await service.capture_windows(runner, page, schema, DatasetOptions().model_dump(), True)
    assert [r["data"]["name"] for r in saved] == ["first", "second"]
    assert [r["original"]["name"] for r in saved] == ["First", "Second"]
