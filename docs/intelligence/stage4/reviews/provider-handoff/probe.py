"""Simulated provider protocol, version 1. No provider client may open a socket."""

import asyncio
import json
import logging
import os
import resource
import secrets
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def prohibit_network(name, args):
    if name in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
        raise RuntimeError("network disabled")


sys.addaudithook(prohibit_network)
os.environ.update(
    ADBOT_API_KEYS=secrets.token_hex(32),
    ADBOT_DATABASE_URL="sqlite:///provider-review.db",
    ADBOT_FIXTURE_MODE="true",
    ADBOT_AI_PROVIDER="disabled",
)
sys.path.insert(0, str(Path.cwd() / "backend"))

import httpx
from pydantic import BaseModel
from sqlalchemy import delete, select

from app import concurrency, provider_quota
from app.agent import capability_registry, model
from app.config import settings
from app.db import Base, ProviderQuota, engine, transaction


class Answer(BaseModel):
    status: str


class DifferentAnswer(BaseModel):
    status: str
    count: int = 0


NOW = 1800000003
provider_quota.time = SimpleNamespace(time=lambda: NOW)
Base.metadata.create_all(engine)
MARKER = "probe_" + secrets.token_hex(15)
PAYLOAD = "task_" + secrets.token_hex(15)
LABEL = '{"status":"ok"}'
LIMIT = {"retry-after": "7", "x-ratelimit-remaining-requests": "0",
         "x-ratelimit-reset-requests": "23s", "x-ratelimit-remaining-tokens": "0",
         "x-ratelimit-reset-tokens": "1m2.5s"}
BAD_FEATURE = {"error": {"message": "response_format is not supported"}}


def valid(*, native=False, content=LABEL, **rest):
    message = {"role": "assistant", "content": content}
    if native:
        return {"message": message, "done": True, "prompt_eval_count": 17, "eval_count": 6, **rest}
    return {"choices": [{"message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 17, "completion_tokens": 6, "total_tokens": 23}, **rest}


class BrokenBody(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'{"error":'
        raise httpx.ReadTimeout("simulated")


def response(item, native):
    if item == "cancel":
        raise asyncio.CancelledError()
    if item == "timeout":
        raise httpx.ReadTimeout("simulated")
    if item == "interrupted":
        return httpx.Response(429, headers=LIMIT, stream=BrokenBody())
    if item == "large":
        return httpx.Response(422, content=b" " * (65 * 1024))
    if item == "ok":
        return httpx.Response(200, json=valid(native=native))
    status, payload, *headers = item
    return httpx.Response(status, json=payload, headers=headers[0] if headers else {})


async def episode(name, *, replies, native=False, another=None, delay=None, cap=None, rpm=0):
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    cfg = settings()
    cfg.ai_provider = "local" if native else "groq"
    cfg.ai_provider_order = cfg.ai_provider + ",openrouter"
    cfg.ai_base_url = "http://a.invalid/v1"
    cfg.groq_base_url = "https://a.invalid/v1"
    cfg.openrouter_base_url = "https://b.invalid/v1"
    cfg.ai_ollama_native = native
    cfg.ai_model = "mock-local" if native else "openai/gpt-oss-probe"
    cfg.openrouter_model = "openai/gpt-oss-alt"
    cfg.ai_retries = 0
    cfg.ai_provider_rpm = rpm
    cfg.ai_provider_tpm = 0
    cfg.ai_max_output_tokens = 800
    cfg.ai_primary_fallback_timeout_seconds = 0.15 if delay else 3
    capability_registry.registry = capability_registry.CapabilityRegistry()
    hosts = {"a.invalid": "A", "b.invalid": "B"}
    identities = {provider_quota.identity(base, ""): peer
                  for (base, _, _), peer in zip(cfg.model_providers(), "AB", strict=True)}
    with transaction() as session:
        session.execute(delete(ProviderQuota))
    wire, reserved, charged, events, outcomes, usage = [], [], [], [], [], []
    leak, delays = [], []
    original_db = concurrency.database_call

    def inspect_text(text, surface):
        if MARKER in text or PAYLOAD in text:
            leak.append(surface)

    class Audit(logging.Handler):
        def emit(self, record):
            inspect_text(record.getMessage(), "log")

    async def dispatch(request):
        body = json.loads(request.content)
        peer = hosts[request.url.host]
        if MARKER in request.content.decode() or (outcomes and PAYLOAD in request.content.decode()):
            leak.append("request")
        fmt = body.get("response_format", {}).get("type", "native" if "format" in body else "prompt")
        wire.append([peer, fmt, len(request.content)])
        i = len(wire) - 1
        if i >= 7:
            raise RuntimeError("dispatch ceiling")
        return response(replies[i] if i < len(replies) else "ok", native and peer == "A")

    @asynccontextmanager
    async def clients(providers, **kwargs):
        async with AsyncExitStack() as stack:
            yield [await stack.enter_async_context(
                httpx.AsyncClient(transport=httpx.MockTransport(dispatch), trust_env=False))
                for _ in providers]

    async def pause(stage):
        if delay == stage and not delays:
            before = time.perf_counter_ns()
            try:
                await asyncio.sleep(0.32)
                complete = True
            except asyncio.CancelledError:
                complete = False
                raise
            finally:
                delays.append([stage, complete, round((time.perf_counter_ns() - before) / 1e6, 2)])

    async def database_call(function, *args, **kwargs):
        await pause(function.__name__)
        return await original_db(function, *args, **kwargs)

    async def charge(prompt, completion, latency, reserve, details):
        if reserve:
            if name == "cancel_admission":
                raise asyncio.CancelledError()
            reserved.append([prompt, completion])
            return len(reserved)
        await pause("ledger")
        charged.append([details, prompt, completion])

    def note(event):
        inspect_text(str(event), "event")
        category = event.get("failure_category")
        events.append("untrusted" if MARKER in str(category) or PAYLOAD in str(category) else category)
        if name == "abort_notification":
            raise TimeoutError("simulated event storage timeout")

    async def one(purpose, schema, objective):
        client = model.ModelClient()
        client.on_provider_event = note
        client.provider_attempt_limit = cap
        try:
            result = await client.request(purpose, {"objective": objective}, schema, charge, timeout_cap_seconds=4)
            result_class = "ok" if result.status == "ok" else "other"
        except (Exception, asyncio.CancelledError) as error:
            result_class = type(error).__name__
            inspect_text(str(error), "exception")
        usage.append(dict(client.usage_totals))
        outcomes.append(result_class)

    observer = Audit()
    logging.getLogger().addHandler(observer)
    try:
        with patch.object(model, "model_clients", clients), patch.object(concurrency, "database_call", database_call):
            await one("route", Answer, PAYLOAD)
            if another:
                await one("verify" if another == "purpose" else "route",
                          DifferentAnswer if another == "schema" else Answer, "second objective")
    finally:
        logging.getLogger().removeHandler(observer)
    sql = {"A": [0, 0, 0], "B": [0, 0, 0]}
    health = 0
    with transaction() as session:
        for row in session.scalars(select(ProviderQuota)):
            if row.key in identities:
                sql[identities[row.key]] = [row.requests, row.tokens, max(0, row.cooldown_until - NOW)]
            else:
                health += int(row.cooldown_until > NOW)
    return dict(name=name, wire=wire, outcomes=outcomes, events=events, reserved=reserved, charged=charged,
                sql=sql, contract_cooldowns=health, exposed=leak, delays=delays, usage=usage,
                elapsed_ms=round((time.perf_counter_ns() - start) / 1e6, 3),
                process_ms=round((time.process_time_ns() - cpu) / 1e6, 3))


async def run():
    usage = {"completion_tokens": 6, "prompt_tokens": 17}
    bad_shape = (200, valid(content=json.dumps({MARKER: False})))
    generation = (400, {"error": {"code": "json_validate_failed", "failed_generation": MARKER}})
    throttled = (429, {"error": {"message": MARKER}}, LIMIT)
    call = {"function": {"name": "ignored", "arguments": {}}}
    refusal = {"message": {"content": [{"type": "refusal", "text": MARKER}]}}
    cases = {
        "exact_receipt": dict(replies=[(200, valid(usage={**usage, "completion_tokens_details": {"reasoning_tokens": 3},
                                                         "prompt_tokens_details": {"cached_tokens": 7}}))]),
        "native_exact": dict(native=True, replies=["ok"]),
        "partial_receipt": dict(replies=[(200, valid(usage={"total_tokens": 6000, "prompt_tokens": 17}))]),
        "inconsistent": dict(replies=[(200, valid(usage={**usage, "total_tokens": 8}))], another="purpose"),
        "bad_counter": dict(replies=[(200, valid(usage={**usage, "completion_tokens": True}))], another="purpose"),
        "bad_counter_refusal": dict(replies=[(200, valid(usage={**usage, "completion_tokens": True}, refusal=MARKER))]),
        "refusal_gateway": dict(replies=[(200, valid(done_reason="safety"))]),
        "native_refusal_gateway": dict(native=True, replies=[(200, valid(native=True, choices=[refusal]))]),
        "refusal_rejection": dict(replies=[(422, {"error": {"choices": [refusal]}})]),
        "declined_throttle": dict(replies=[(429, {"error": {"code": "content_policy_violation"}}, LIMIT)]),
        "ambiguous_accepted": dict(replies=[(202, {"status": "pending"})]),
        "invalid_shape_purpose": dict(replies=[bad_shape], another="purpose"),
        "invalid_shape_schema": dict(replies=[bad_shape], another="schema"),
        "invalid_shape_same": dict(replies=[bad_shape], another="same"),
        "validation_control": dict(replies=[generation], another="purpose"),
        "downgrade_control": dict(replies=[(422, BAD_FEATURE)]),
        "generated_diagnostic": dict(replies=[(422, {**BAD_FEATURE, "usage": usage})], another="purpose"),
        "generated_compatible": dict(replies=[(422, {**BAD_FEATURE, "usage": {"input_tokens": 43, "output_tokens": 4}})], another="purpose"),
        "generated_subcount": dict(replies=[(422, {**BAD_FEATURE, "usage": {"completion_tokens_details": {"reasoning_tokens": 5}}})], another="purpose"),
        "generated_native_tool": dict(native=True, replies=[(400, {"message": {"content": "", "tool_calls": [call]}})]),
        "generated_native_text": dict(native=True, replies=[(400, {"message": {"content": MARKER}})]),
        "generated_over_size": dict(replies=[(413, {"usage": usage})]),
        "throttle": dict(replies=[throttled], another="purpose"),
        "large_rejection": dict(replies=["large"]),
        "partial_rejection": dict(replies=["interrupted"]),
        "lost_reply": dict(replies=["timeout"]),
        "bounded": dict(replies=[generation], cap=1),
        "zero": dict(replies=[], cap=0),
        "both_unusable": dict(replies=[(503, {}), (502, {})]),
        "bounded_rpm": dict(replies=[(422, BAD_FEATURE)], rpm=1),
        "cancel_inflight": dict(replies=["cancel"]),
        "cancel_admission": dict(replies=[]),
        "abort_notification": dict(replies=[bad_shape]),
        "slow_ledger": dict(replies=["ok"], delay="ledger"),
        "slow_sql": dict(replies=["ok"], delay="settle"),
        "slow_throttle": dict(replies=[throttled], delay="cooldown"),
    }
    samples = [await episode(name, **kwargs) for name, kwargs in cases.items()]
    print(json.dumps(dict(samples=samples, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


if __name__ == "__main__":
    asyncio.run(run())
