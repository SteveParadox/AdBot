"""A proxy can attach an explicit refusal in addition to the selected wire format."""
import json

import httpx
import pytest

from app.agent.model import ModelClient, ModelRefusal
from test_provider_error_integrity import Ledger, peers  # noqa: F401
from test_provider_reliability import Reply, provider, reply, simulate  # noqa: F401


@pytest.fixture
def gateway(peers, monkeypatch, native):  # noqa: F811
    if native:
        monkeypatch.setattr(peers, "ai_provider_order", "local,openrouter")
        monkeypatch.setattr(peers, "ai_base_url", "http://127.0.0.1:11434/v1")
        monkeypatch.setattr(peers, "ai_ollama_native", True)


def response(native, status):
    message = {"content": json.dumps({"status": status})}
    if native:
        return {"message": message, "done": True, "prompt_eval_count": 20, "eval_count": 10}
    return {"choices": [{"message": message}], "usage": {"prompt_tokens": 20, "completion_tokens": 10}}


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("signal", ["stop", "message", "choice", "status", "invalid", "rejection", "part", "filtered"])
async def test_alternate_protocol_decline_ends_the_attempt(native, signal, gateway, monkeypatch):
    body = response(native, "would otherwise pass")
    if native:
        other = {}
        body["choices"] = [other]
    else:
        other = body
    if signal in {"stop", "invalid", "rejection"}:
        other["finish_reason" if native else "done_reason"] = "content_filter"
    elif signal == "message":
        other["message"] = {"refusal": "declined"}
    elif signal == "choice":
        other["refusal"] = "declined"
    elif signal == "part":
        other["message"] = {"content": [{"type": "refusal", "refusal": "declined"}]}
    elif signal == "filtered":
        other["message"] = {"status": "content_filter"}
    else:
        other["status"] = "blocked"
    if signal == "invalid":
        if native:
            body["eval_count"] = float("nan")
        else:
            body["usage"]["prompt_tokens"] = float("nan")
    wire = httpx.Response(403 if signal == "rejection" else 200, content=json.dumps(body))
    calls = simulate(monkeypatch, wire, reply())
    model, ledger, events = ModelClient(), Ledger(), []
    model.on_provider_event = events.append
    with pytest.raises(ModelRefusal):
        await model.request("route", {}, Reply, ledger)
    assert len(calls) == len(ledger.admitted) == len(ledger.charged) == 1
    assert not events and not model.models_used and not model.authentication_rejections
    assert ledger.charged == (ledger.admitted if signal in {"invalid", "rejection"} else [(20, 10)])


@pytest.mark.parametrize("native", [False, True])
async def test_ordinary_payload_text_is_not_protocol_metadata(native, gateway, monkeypatch):
    calls = simulate(monkeypatch, httpx.Response(200, json=response(native, "blocked")))
    ledger = Ledger()
    accepted = await ModelClient().request("route", {}, Reply, ledger)
    assert accepted.status == "blocked" and len(calls) == 1 and ledger.charged == [(20, 10)]
