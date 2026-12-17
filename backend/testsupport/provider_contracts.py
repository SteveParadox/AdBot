"""Reproducible development probes using HTTP test doubles and isolated SQL.

Run from backend via python -m testsupport.provider_contracts --out PATH.
Use the same file against both revisions. No external model or endpoint is used.
"""
import argparse
import asyncio
from collections import Counter
from contextlib import ExitStack, chdir
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import statistics
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from pydantic import BaseModel, SecretStr, ValidationError, create_model


class Answer(BaseModel):
    status: str


# Each entry tests a distinct outcome or failure boundary. These are author-
# selected development probes, not an independent evaluation of model quality.
CASES = (
    "completed", "wrong_sender", "unfinished", "nonfinite_envelope", "refusal",
    "blocked_generation", "truncated_safety", "usage_conflict", "invalid_subset",
    "missing_usage", "timeout", "server_interruption", "accounting_interruption",
    "admission_deadline", "cross_purpose", "cross_schema", "same_contract",
    "adaptive_rejection", "echoed_generation", "immutable_contract",
    "evidence_recency", "repeated_observation", "constrained_tokens",
    "local_only", "deployment_scope", "nonchat_fallback",
)


def completion(**changes):
    return {
        "choices": [{"message": {"role": "assistant", "content": '{"status":"accepted"}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 15, "completion_tokens": 3}, **changes,
    }


def response(case, index):
    if index == 1:
        if case == "timeout":
            raise httpx.ReadTimeout("simulated connection")
        if case == "server_interruption":
            return httpx.Response(503)
        if case == "adaptive_rejection":
            return httpx.Response(422, json={"error": {"message": "Unsupported response_format json_schema"}})
        if case == "echoed_generation":
            return httpx.Response(400, json={"error": {"message": "Invalid answer",
                "failed_generation": "unsupported response_format json_schema"}})
        if case == "blocked_generation":
            return httpx.Response(400, json={"error": {"code": "content_filter"}})
        if case == "nonfinite_envelope":
            return httpx.Response(200, content=json.dumps(completion(extra=float("nan"))).encode())
        body = completion()
        choice = body["choices"][0]
        if case == "wrong_sender":
            choice["message"]["role"] = "user"
        elif case == "unfinished":
            body["status"] = "in_progress"
        elif case == "refusal":
            choice["message"]["refusal"] = "declined"
        elif case == "truncated_safety":
            choice["finish_reason"] = "safety"
        elif case == "usage_conflict":
            body["usage"]["total_tokens"] = 100
        elif case == "invalid_subset":
            body["usage"]["prompt_tokens_details"] = {"cached_tokens": 36}
        elif case == "missing_usage":
            body.pop("usage")
        elif case in {"cross_purpose", "cross_schema", "same_contract"}:
            choice["message"]["content"] = "{}"
        return httpx.Response(200, json=body)
    return httpx.Response(200, json=completion())


def grade(case, answers, bodies, receipts, events, usage):
    models = [body["model"] for body in bodies]
    first, peer = "openai/gpt-oss-fixture", "peer"
    if case in {"wrong_sender", "unfinished"}:
        return answers == ["failed"] and models == [first] and sum(usage.values()) > 0
    if case in {"nonfinite_envelope", "usage_conflict", "invalid_subset"}:
        return answers == ["failed"] and models == [first] and usage["estimated_output"] > 0
    if case in {"refusal", "truncated_safety", "blocked_generation"}:
        return answers == ["refused"] and models == [first]
    if case == "accounting_interruption":
        return answers == ["accounting_error"] and models == [first] and len(receipts) == 1
    if case == "admission_deadline":
        return answers == ["expired"] and not models and not events["quota_requests"] and not events["quota_tokens"]
    if case == "immutable_contract":
        return answers == ["failed"] and not models
    if case == "echoed_generation":
        return (answers[-1] == "accepted" and models.count(first) == 2
                and bodies[-1].get("response_format", {}).get("type") == "json_schema")
    if not answers or any(answer != "accepted" for answer in answers):
        return False
    if case in {"cross_purpose", "cross_schema", "same_contract"}:
        return models == [first, peer, peer if case == "same_contract" else first]
    if case in {"timeout", "server_interruption", "missing_usage"}:
        return (models == ([first] if case == "missing_usage" else [first, peer])
                and usage["estimated_input"] > 0 and usage["estimated_output"] > 0
                and all(p + c > 0 for p, c in receipts))
    if case == "adaptive_rejection":
        return [body["response_format"]["type"] for body in bodies] == ["json_schema", "json_object"]
    if case == "evidence_recency":
        memory = json.loads(bodies[0]["messages"][1]["content"])["session_memory"]
        return "latest" in {row["id"] for row in memory["evidence"]} and len(memory["evidence"]) <= 8
    if case == "repeated_observation":
        return bodies[0]["messages"][1]["content"].count("a unique segment") == 1
    if case == "constrained_tokens":
        return models == [first] and events["max_admission"] <= 1400
    if case in {"local_only", "deployment_scope", "nonchat_fallback"}:
        if case == "local_only":
            return len(models) == events["local_calls"] == 1
        return models == [peer]
    return models == [first] and usage["reported_input"] + usage["reported_output"] == 18


async def run_case(case):
    from app.agent import capability_registry, model
    from app.agent.capabilities import WireProfile
    from app.config import settings
    from app.db import ProviderQuota, transaction
    from app.provider_quota import identity

    single = case in {"wrong_sender", "unfinished", "nonfinite_envelope", "usage_conflict", "invalid_subset",
                      "admission_deadline", "echoed_generation", "constrained_tokens", "missing_usage"}
    cfg = settings()
    values = dict(
        ai_provider="groq", ai_model="openai/gpt-oss-fixture", ai_provider_order="groq" if single else "groq,openrouter",
        ai_fallback_provider="disabled", ai_ollama_native=False, ai_retries=0,
        ai_max_output_tokens=800, ai_max_request_chars=36000, ai_provider_tpm=1400 if case == "constrained_tokens" else 0,
        ai_routing_reviews=(), ai_wire_profiles={}, ai_provider_rpm=0, ai_context_windows={}, ai_json_mode=True,
        groq_base_url="https://first.test/v1", groq_api_key=SecretStr(secrets.token_hex()),
        openrouter_base_url="https://peer.test/v1", openrouter_api_key=SecretStr(secrets.token_hex()),
        openrouter_model="peer", outbound_proxy_enabled=False,
    )
    try:
        if case == "local_only":
            if not hasattr(cfg, "ai_local_only_purposes"):
                return {"case": case, "success": False, "unsupported": True}
            values.update(ai_local_only_purposes=("verify",), ai_provider_order="groq,local",
                          ai_base_url="http://local.test/v1")
        if case in {"deployment_scope", "nonchat_fallback"}:
            profile = WireProfile(allowed_purposes=("synthesize",)) if case == "deployment_scope" else WireProfile(family="embedding")
            values.update(ai_wire_profiles={"groq:openai/gpt-oss-fixture": profile})
    except ValidationError:
        return {"case": case, "success": False, "unsupported": True}

    requests, receipts, answers, clients = [], [], [], []
    events = Counter()
    transport = httpx.AsyncClient
    clock = [100.0]

    def respond(request):
        requests.append(json.loads(request.content))
        events["wire_bytes"] += len(request.content)
        if request.url.host == "local.test":
            events["local_calls"] += 1
        return response(case, len(requests))

    def account(p, c, latency, reserve, receipt):
        if reserve:
            events["admissions"] += 1
            events["max_admission"] = max(events["max_admission"], p + c)
            if case == "admission_deadline":
                clock[0] += 10
            return p, c
        receipts.append((p, c))
        if case == "accounting_interruption" and len(receipts) == 1:
            raise httpx.ReadTimeout("simulated local accounting failure")

    async def ask(kind, payload, schema=Answer):
        client = model.ModelClient()
        clients.append(client)
        try:
            result = await client.request(kind, payload, schema, account, timeout_cap_seconds=5)
            answers.append(result.status)
        except model.ModelRefusal:
            answers.append("refused")
        except model.ModelDeadlineExceeded:
            answers.append("expired")
        except model.ModelAccountingError:
            answers.append("accounting_error")
        except model.ModelError:
            answers.append("failed")

    with ExitStack() as stack:
        for k, v in values.items():
            stack.enter_context(patch.object(cfg, k, v))
        stack.enter_context(patch.object(capability_registry, "registry", capability_registry.CapabilityRegistry()))
        stack.enter_context(patch.object(httpx, "AsyncClient",
                                         lambda **kw: transport(transport=httpx.MockTransport(respond), **kw)))
        if case == "admission_deadline":
            stack.enter_context(patch.object(model, "time", SimpleNamespace(monotonic=lambda: clock[0])))
        payload = {"objective": "Summarize the logged changes."}
        if case == "immutable_contract":
            payload.update(purpose="publish", schema={"type": "null"})
        elif case == "evidence_recency":
            payload["session_memory"] = {"evidence": [
                *({"id": str(i), "quote": f"Old value {i}"} for i in range(12)),
                {"id": "latest", "quote": "The logged changes supersede those values."}]}
        elif case in {"constrained_tokens", "repeated_observation"}:
            page = "a unique segment " + ("description " * (600 if case == "constrained_tokens" else 110))
            payload["current_page"] = {"text": page, "viewport_text": page}
        started = time.perf_counter()
        await ask("decide" if case in {"repeated_observation", "evidence_recency"} else "verify", payload)
        if case in {"same_contract", "cross_schema", "cross_purpose", "echoed_generation"}:
            contract = create_model("Answer", status=(str, ...), other=(str, "")) if case == "cross_schema" else Answer
            await ask("route" if case == "cross_purpose" else "verify", payload, contract)
        elapsed_ms = round(1000 * (time.perf_counter() - started), 3)
        with transaction() as session:
            for base, key, _ in cfg.model_providers():
                row = session.get(ProviderQuota, identity(base, key.get_secret_value()))
                if row:
                    events["quota_requests"] += row.requests
                    events["quota_tokens"] += row.tokens
    usage = sum((Counter(client.usage_totals) for client in clients), Counter())
    return {"case": case, "success": grade(case, answers, requests, receipts, events, usage),
            "outcomes": answers, "elapsed_ms": elapsed_ms, "dispatches": len(requests), "settlements": len(receipts),
            "usage": dict(usage), "accounting": dict(events)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repeat", default=3, type=int, choices=range(1, 11))
    args = parser.parse_args()
    digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows = []
    logging.disable(logging.WARNING)
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp) / "isolated"
        home.mkdir()
        with chdir(home), patch.dict(os.environ, {
            "ADBOT_API_KEYS": secrets.token_hex(), "ADBOT_ENVIRONMENT": "development",
            "ADBOT_DATABASE_URL": f"sqlite:///{home / 'probes.db'}", "ADBOT_FIXTURE_MODE": "true",
        }, clear=True):
            from app.db import Base, engine
            Base.metadata.create_all(engine)
            for trial in range(args.repeat):
                for case in CASES:
                    rows.append({"trial": trial + 1, **asyncio.run(run_case(case))})
            engine.dispose()
    ms = sorted(row["elapsed_ms"] for row in rows if "elapsed_ms" in row)
    result = {"version": 1, "harness_sha256": digest, "mode": "simulated-provider",
              "unique_probes": len(CASES), "trials_per_probe": args.repeat,
              "satisfied": sum(row["success"] for row in rows), "attempts": len(rows),
              "unsupported": sum(row.get("unsupported", False) for row in rows),
              "median_ms": statistics.median(ms), "p95_ms": ms[(95 * len(ms) - 1) // 100],
              "latency_samples": len(ms), "dispatches": sum(row.get("dispatches", 0) for row in rows)}
    args.out.write_text(json.dumps({**result, "observations": rows}, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
