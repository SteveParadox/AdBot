"""Preserve admitted normalization and withhold ambiguous model evidence."""

import asyncio
from types import SimpleNamespace

import pytest

from app.extraction import service
from app.extraction.privacy import PrivateObservation, public_evidence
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


@pytest.mark.parametrize("separator", ["\n", "\r", "\x85", "\u2028", "\u2029", "\v"])
def test_wrapped_access_value_cannot_be_exposed_by_line_redaction(separator):
    for label in ("Note auth=", "https://example.test/?signature=", "token=prefix"):
        private = label + separator + "INERT_CONTINUATION"
        with pytest.raises(PrivateObservation):
            public_evidence(private)
        excerpt = public_evidence("Public catalogue" + separator + private)
        assert "Public catalogue" in excerpt
        assert "INERT_CONTINUATION" not in excerpt
