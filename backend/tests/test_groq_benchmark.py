"""Offline tests of the opt-in Groq harness. Never use operator credentials."""
import json
from pathlib import Path
import sys

import httpx
import pytest

from app.agent.model import ModelClient
from app.research.contracts import Support, Verification

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    from scripts import benchmark_groq as bench
    import scripts.adbot_gym.grade  # noqa: F401
finally:
    sys.path.pop(0)


async def test_benchmark_does_not_follow_redirects_or_exceed_budget():
    model = bench.MODELS["components"]
    meter = bench.Meter(1, model)
    body = {"model": model, "max_completion_tokens": 512}
    with pytest.raises(ValueError):
        await meter.admit(httpx.Request("POST", "https://example.test/chat/completions", json=body))
    request = httpx.Request("POST", bench.BASE + "/chat/completions", json=body)
    await meter.admit(request)
    await meter.measure(httpx.Response(429))
    with pytest.raises(RuntimeError):
        await meter.admit(request)
    assert meter.stop == "HTTP 429"
    assert len(meter.calls) == 1


async def test_budget_counts_rejected_requests():
    meter = bench.Meter(1, bench.MODELS["components"])
    request = httpx.Request("POST", bench.BASE + "/chat/completions",
                            json={"model": meter.model, "max_completion_tokens": 512})
    await meter.admit(request)
    await meter.measure(httpx.Response(400))
    with pytest.raises(RuntimeError):
        await meter.admit(request)
    assert meter.stop == "budget"


async def test_research_counts_false_completions_and_does_not_send_labels(monkeypatch):
    cases = [c for c in json.loads((ROOT / "scripts/adbot_gym/v1.json").read_bytes())["cases"]
             if c["kind"] == "fact"]

    async def verify(self, kind, payload, schema, *args, **kwargs):
        assert kind == "research_verify" and schema is Verification
        assert set(payload).isdisjoint({"expect", "support", "complete", "split"})
        return Verification(checks=[Support(claim=i, status="supported", evidence=c["evidence"])
                                    for i, c in enumerate(payload["candidates"])])

    monkeypatch.setattr(ModelClient, "request", verify)
    for group in [cases[:5], cases[5:]]:
        result = await bench.research_batch(group)
        assert len(result["outcomes"]) == 5 and result["correct"]
        assert all(not row["false_complete"] for row in result["outcomes"])


def test_decision_requires_checked_state_and_correct_modal_scope():
    from types import SimpleNamespace

    choice = SimpleNamespace(decision="SET_CHECKED", checked=True, target=SimpleNamespace(element_id="a"))
    assert not bench.grade("decide", choice, {}, "SET_CHECKED")
    choice.target.element_id = "b"
    assert bench.grade("decide", choice, {}, "SET_CHECKED")
    choice.checked = False
    assert not bench.grade("decide", choice, {}, "SET_CHECKED")
