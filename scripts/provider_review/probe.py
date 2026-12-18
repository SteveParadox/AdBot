"""Independent, fixture-only model/provider checks. No project tests or test helpers."""

# ruff: noqa: E402
import asyncio
from contextlib import asynccontextmanager, AsyncExitStack
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch


def offline(event, args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.sendto",
        "subprocess.Popen",
    }:
        raise OSError("Non-fixture I/O prohibited")


sys.addaudithook(offline)
assert len(os.sched_getaffinity(0)) == 1
tree = sys.argv[1]
assert tree in {"main", "before", "after"}
# The snapshots are read only. All SQLite state and settings lookup run in temporary storage.
source = Path.cwd().resolve()
sys.path.insert(0, str(source))
scratch = tempfile.TemporaryDirectory(prefix="adbot-provider4-", dir="/tmp")
work = Path(scratch.name) / "only-fixtures"
work.mkdir()
os.chdir(work)
os.environ.clear()
os.environ.update(
    ADBOT_API_KEYS="z" * 36,
    ADBOT_FIXTURE_MODE="true",
    ADBOT_DATABASE_URL="sqlite:///" + str(work / "sample.sqlite"),
)
logging.disable(logging.CRITICAL)
import httpx
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import delete, select
from app import db, provider_quota as quota
from app.config import Settings, settings, ResearchBudget
from app.agent import model, capability_registry
from app.agent.model_context import request_system
from app.agent.provider_routing import RoutingReview, routing_signature
from app.agent.runner import AgentRunner
from app.agent.contracts import Verification
from app.agent.api import task_output
from app.research.service import Research
from app.concurrency import active_io, IOExecutor

db.Base.metadata.create_all(db.engine)
candidate = "ai_local_only_purposes" in Settings.model_fields
stamp = 360025.0
quota.time = SimpleNamespace(time=lambda: stamp)
MARKER = "fixture-reply-only-913"
INPUT = "Read the date on the invitation."
PAYLOAD = {"objective": INPUT}
DEFAULT = "groq,openrouter"
cases = []


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    year: int


def config(order=DEFAULT, **overrides):
    params = dict(
        ai_provider=order.split(",")[0] if order else "groq",
        ai_provider_order=order,
        ai_model="openai/gpt-oss-20b",
        ai_max_output_tokens=768,
        ai_retries=0,
        ai_base_url="http://127.0.0.1:9034/v1",
        ai_api_key="fixture-local",
        ai_fallback_base_url="http://127.0.0.1:9035/v1",
        ai_fallback_model="fixture-private",
        agent_fallback_tokens=900,
        groq_base_url="https://127.0.0.1:9031/v1",
        groq_api_key="fixture-a",
        openrouter_base_url="https://127.0.0.1:9032/v1",
        openrouter_api_key="fixture-b",
        openrouter_model="openai/gpt-oss-20b",
        google_api_key="fixture-c",
        google_base_url="https://127.0.0.1:9033/v1",
        google_model="gemini-fixture",
        groq_secondary_api_key="fixture-d",
        nvidia_base_url="https://127.0.0.1:9036/v1",
        nvidia_api_key="fixture-e",
        ai_failure_cooldown_seconds=2,
    )
    params.update(overrides)
    actual = Settings(_env_file=None, **params)
    settings().__dict__.update(actual.__dict__)
    return settings()


def envelope(year=2025, *, usage=True, finish="stop", content=None, message=None, **extra):
    msg = dict(role="assistant", content=content if content is not None else json.dumps({"year": year}))
    msg.update(message or {})
    body = {"choices": [{"message": msg, "finish_reason": finish}], **extra}
    if usage is not False:
        body["usage"] = (
            {"prompt_tokens": 51, "completion_tokens": 8, "total_tokens": 59} if usage is True else usage
        )
    return body


def http(code=200, data=None, headers=None):
    data = envelope() if data is None else data
    kw = {"content": data} if isinstance(data, (bytes, str)) else {"json": data}
    return httpx.Response(code, **kw, headers=headers or {})


def ok(**kwargs):
    return http(data=envelope(**kwargs))


def error(status=400, **detail):
    return http(status, {"error": detail})


def sample(name, sever, rule, *, new=False, group="wire"):
    def register(fn):
        cases.append((name, sever, rule, new, group, fn))
        return fn

    return register


class Probe:
    def __init__(self):
        self.calls = []
        self.opens = []
        self.events = []
        self.plan = []
        self.admissions = []
        self.settlements = []
        self.record = {}
        self.clients = []
        self.client = self.new()
        self.sequence = []

    def new(self):
        c = model.ModelClient()
        c.on_provider_event = self.events.append
        self.clients.append(c)
        return c

    def send(self, *steps):
        self.plan.extend(steps)

    def account(self, prompt, completion, latency, reserve, metadata):
        if reserve:
            self.admissions.append(
                dict(
                    prompt=prompt,
                    completion=completion,
                    provider=metadata.get("provider"),
                    purpose=metadata.get("purpose"),
                    primary=metadata.get("primary_attempt"),
                    route=metadata.get("routing", {}).get("source"),
                )
            )
            return len(self.admissions)
        self.settlements.append([metadata, prompt, completion])

    async def respond(self, req):
        assert req.url.host == "127.0.0.1"
        wire = json.loads(req.content)
        user = wire["messages"][1]["content"]
        payload = json.loads(user[0]["text"] if isinstance(user, list) else user)
        label = {
            9031: "groq",
            9032: "openrouter",
            9033: "google",
            9034: "local",
            9035: "local",
            9036: "nvidia",
        }[req.url.port]
        self.calls.append(
            dict(
                provider=label,
                purpose=payload.get("purpose"),
                size=len(req.content),
                fmt=wire.get("response_format", {}).get("type", "native" if "format" in wire else "prompt"),
                in_prompt="schema" in payload,
                reasoning=any(z in wire for z in ("reasoning", "reasoning_effort")),
                native_context=wire.get("options", {}).get("num_ctx"),
                visual=isinstance(user, list),
                output=wire.get("max_completion_tokens")
                or wire.get("max_tokens")
                or wire.get("options", {}).get("num_predict"),
                objective_ok=payload.get("objective") == INPUT,
                echoed=MARKER.encode() in req.content,
            )
        )
        self.sequence.append(payload)
        if not self.plan:
            raise AssertionError(f"Unexpected dispatch number {len(self.calls)}")
        step = self.plan.pop(0)
        if callable(step):
            return await step(req)
        if isinstance(step, BaseException):
            raise step
        return step

    @asynccontextmanager
    async def transport(self, providers, **kwargs):
        mapping = {
            9031: "groq",
            9032: "openrouter",
            9033: "google",
            9034: "local",
            9035: "local",
            9036: "nvidia",
        }
        self.opens.append(
            dict(
                names=[mapping[httpx.URL(row[0]).port] for row in providers],
                local=kwargs.get("provider_locality"),
                redirects=kwargs.get("follow_redirects"),
                trust_env=kwargs.get("trust_env"),
            )
        )
        async with AsyncExitStack() as stack:
            clients = [
                await stack.enter_async_context(
                    httpx.AsyncClient(
                        transport=httpx.MockTransport(self.respond), trust_env=False, follow_redirects=False
                    )
                )
                for _ in providers
            ]
            yield clients

    async def invoke(
        self, kind="route", *, client=None, payload=None, schema=Verdict, charge=None, timeout=12, **kw
    ):
        return await self.outcome(
            (client or self.client).request(
                kind,
                payload if payload is not None else dict(PAYLOAD),
                schema,
                charge or self.account,
                timeout_cap_seconds=timeout,
                **kw,
            )
        )

    async def outcome(self, coroutine):
        try:
            value = await coroutine
            answer = (
                value.year
                if isinstance(value, Verdict)
                else ("none" if value is None else type(value).__name__)
            )
        except (
            model.ModelError,
            model.ModelBudgetExceeded,
            RuntimeError,
            ValueError,
            InterruptedError,
            asyncio.CancelledError,
        ) as ex:
            answer = type(ex).__name__
            self.record.setdefault("errors", []).append(
                dict(
                    error=answer,
                    categories=[f.get("failure_category") for f in getattr(ex, "failures", [])],
                    marker_visible=MARKER in str(ex),
                )
            )
        self.record.setdefault("results", []).append(answer)
        return answer

    def row(self, name):
        cfg = settings()
        if name == "local" and cfg.ai_fallback_provider == "local":
            endpoint, val, _ = cfg.model_providers()[-1]
        else:
            endpoint, val, _ = cfg.provider_endpoint(name)
        k = quota.identity(endpoint, val.get_secret_value())
        with db.Session() as session:
            row = session.get(db.ProviderQuota, k)
            return [row.requests, row.tokens, max(0, row.cooldown_until - stamp)] if row else [0, 0, 0]

    @property
    def path(self):
        return [x["provider"] for x in self.calls]

    @property
    def formats(self):
        return [x["fmt"] for x in self.calls]

    @property
    def reserved(self):
        x = self.admissions[0]
        return x["prompt"] + x["completion"]

    def retained(self):
        return bool(
            self.settlements
            and sum(self.settlements[0][1:]) == self.reserved
            and self.row("groq")[1] >= self.reserved
        )

    def capture(self):
        return dict(
            wire=self.calls,
            opened=self.opens,
            admissions=self.admissions,
            settlements=self.settlements,
            event_categories=[e.get("failure_category") for e in self.events],
            marker_in_events=MARKER in json.dumps(self.events),
            usage=[c.usage_totals for c in self.clients],
            quota={name: self.row(name) for name in ("groq", "openrouter", "google", "local", "nvidia")},
            **self.record,
        )


@sample(
    "normal", "high", "One validated result, one exact settlement, no echoed source, and no redundant schema."
)
async def normal(p):
    p.send(
        ok(
            usage=dict(
                prompt_tokens=51,
                completion_tokens=8,
                total_tokens=59,
                completion_tokens_details={"reasoning_tokens": 5},
                prompt_tokens_details={"cached_tokens": 19},
            )
        )
    )
    a = await p.invoke()
    return (
        a == 2025
        and p.path == ["groq"]
        and p.settlements == [[1, 51, 8]]
        and p.row("groq") == [1, 59, 0]
        and p.client.usage_totals["reasoning_tokens"] == 5
        and p.client.usage_totals["cached_tokens"] == 19
        and p.formats == ["json_schema"]
        and not p.calls[0]["in_prompt"]
    )


@sample(
    "missing-receipt",
    "high",
    "Missing receipts retain both reserved dimensions, reported counters remain zero.",
)
async def no_receipt(p):
    p.send(ok(usage=False))
    return await p.invoke() == 2025 and p.retained() and p.client.usage_totals["reported_input"] == 0


@sample(
    "partial-receipt-large-total",
    "high",
    "A known total raises the inferred missing dimension without marking it reported.",
)
async def partial(p):
    p.send(ok(usage={"completion_tokens": 12, "total_tokens": 4000}))
    return (
        await p.invoke() == 2025
        and p.row("groq")[1] == 4000
        and p.client.usage_totals["estimated_input"] == 3988
        and p.client.usage_totals["reported_input"] == 0
    )


def malformed(name, primary):
    @sample(
        name, "high", "Do not accept the invalid first answer. Fail over once and keep the objective unchanged."
    )
    async def check(p):
        p.send(primary(), ok(year=2026))
        return (
            await p.invoke() == 2026
            and p.path == ["groq", "openrouter"]
            and all(x["objective_ok"] for x in p.calls)
            and len(p.settlements) == 2
        )


malformed("wrong-role", lambda: ok(message={"role": "system"}))
malformed("unfinished", lambda: ok(status="in_progress"))
malformed("duplicate-answer-field", lambda: ok(content='{"year":2019,"year":2025}'))
malformed("finish-tool", lambda: ok(finish="tool_calls", message={"tool_calls": [{"id": "pending"}]}))
malformed("bad-total", lambda: ok(usage={"prompt_tokens": 1, "completion_tokens": 8, "total_tokens": 1}))
malformed(
    "bad-reasoning",
    lambda: ok(
        usage={
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "completion_tokens_details": {"reasoning_tokens": 7},
        }
    ),
)
malformed("bad-usage-type", lambda: ok(usage={"prompt_tokens": "55"}))
malformed("large-reply", lambda: http(data=b"x" * 2000001))
malformed(
    "duplicate-envelope",
    lambda: http(data=b'{"choices":[],"choices":' + json.dumps(envelope()["choices"]).encode() + b"}"),
)


def refusal(name, primary):
    @sample(
        name,
        "high",
        "Terminal provider refusal. No negotiation, backup generation, or untrusted text in events.",
        group="refusal",
    )
    async def check(p):
        p.send(primary(), ok(year=2026))
        return (
            await p.invoke() == "ModelRefusal"
            and p.path == ["groq"]
            and MARKER not in json.dumps(p.events)
            and p.row("groq")[1] > 0
        )


refusal("explicit-refusal", lambda: ok(message={"refusal": MARKER}, usage={"prompt_tokens": "not-a-count"}))
refusal("safety-stop", lambda: ok(finish="safety"))
refusal("error-refusal", lambda: error(403, code="content_policy_violation", message=MARKER))
refusal("error-refusal-long", lambda: error(403, code="content_policy_violation", message=MARKER + "x" * 9200))
refusal(
    "refusal-exponent",
    lambda: http(
        data=json.dumps(envelope(message={"refusal": MARKER}, usage={"prompt_tokens": "counter"})).replace(
            '"counter"', "1e309"
        )
    ),
)
refusal(
    "refusal-not-a-number",
    lambda: http(
        data=json.dumps(envelope(finish="content_filter", usage={"prompt_tokens": "counter"})).replace(
            '"counter"', "NaN"
        )
    ),
)


def groq_generation(name, padding, code="json_validate_failed"):
    @sample(
        name,
        "high",
        "Typed failed generation retains its reservation and never downgrades later calls. Correctable JSON errors retry on the original deployment.",
        group="generation",
    )
    async def check(p):
        p.send(
            error(code=code, failed_generation=MARKER + " unsupported response_format " + ("x" * padding)),
            ok(year=2026),
            ok(year=2027),
        )
        first = await p.invoke()
        second = await p.invoke(client=p.new())
        expected = ["groq", "groq" if code == "json_validate_failed" else "openrouter", "groq"]
        return (
            first == 2026
            and second == 2027
            and p.path == expected
            and p.retained()
            and p.formats[-1] == "json_schema"
            and not any(x["echoed"] for x in p.calls)
            and MARKER not in json.dumps(p.events)
        )


groq_generation("groq-short-json", 70)
groq_generation("groq-long-json", 9200)
groq_generation("groq-short-tool", 70, "tool_use_failed")
groq_generation("groq-long-tool", 9200, "tool_use_failed")


@sample(
    "bad-generation-alone-long",
    "high",
    "A large typed JSON-generation error on a single provider retains usage and recovers with the compatible wire contract.",
    group="generation",
)
async def alone(p):
    config("groq")
    p.send(error(code="json_validate_failed", failed_generation="x" * 11200), ok(year=2026))
    return await p.invoke() == 2026 and p.path == ["groq"] * 2 and p.retained()


@sample(
    "single-json-recovery",
    "high",
    "Correctable failed JSON on the only provider retries the same objective with prompt schema and validates.",
    group="generation",
)
async def correction(p):
    config("groq")
    p.send(error(code="json_validate_failed", failed_generation=MARKER + "x" * 9300), ok(year=2026))
    return await p.invoke() == 2026 and p.formats == ["json_schema", "json_object"] and p.calls[1]["in_prompt"]


def job_for_agent(*, limit=20000, max_calls=4, cancellation=False, paused=False, mode="supervised"):
    with db.transaction() as s:
        site = db.Website(
            owner="fixtures",
            name="only",
            base_url="http://127.0.0.1/",
            allowed_domains=["127.0.0.1"],
            configuration={"max_pages": 8, "max_duration_seconds": 120, "retries": 1},
        )
        s.add(site)
        s.flush()
        now = time.time()
        job = db.Job(
            owner="fixtures",
            website_id=site.id,
            job_type="agent",
            status="paused" if paused else "running",
            snapshot={
                "configuration": site.configuration,
                "allowed_domains": site.allowed_domains,
                "base_url": site.base_url,
            },
            started_at=now,
            lease_until=now + 120,
            lease_token="test-lease",
            cancel_requested=cancellation,
            pause_requested=paused,
        )
        s.add(job)
        s.flush()
        opts = dict(
            success_criteria=[INPUT],
            mode=mode,
            max_steps=9,
            max_tokens=limit,
            allow_form_input=False,
            visual_reasoning=False,
            session_persistence=False,
            memory_enabled=False,
            output_format="answer",
        )
        memory = {
            "planning": {"plan": {"intent": {"entities": []}}},
            "adaptive_budget": {
                "version": 1,
                "tier": "configured",
                "max_steps": 8,
                "max_model_calls": max_calls,
                "max_tokens": limit,
                "deadline": now + 110,
            },
        }
        s.add(db.AgentTask(job_id=job.id, objective=INPUT, mode=mode, options=opts, memory=memory))
        return job.id


def attach(p, runner):
    p.clients.append(runner.model)
    with db.Session() as s:
        state = task_output(s.get(db.Job, runner.id), s.get(db.AgentTask, runner.id))
        fields = ["prompt_tokens", "completion_tokens", "model_calls", "status"]
        p.record["agent"] = {key: state[key] for key in fields}
        p.record["agent"].update(
            {
                key: value
                for key, value in state["budget"].items()
                if key not in {"elapsed_seconds", "remaining_seconds"}
            }
        )
        p.record["agent"]["request_count"] = len(state["memory"].get("model_requests", []))
        p.record["agent"]["usage_count"] = len(state["memory"].get("model_usage", {}))
        p.record["agent"]["failure_count"] = state["execution"]["provider_failures"]
        p.record["agent"]["marker_in_api"] = MARKER in json.dumps(state)
        p.record["agent"]["last_provider"] = state["execution"]["provider"]
        p.record["agent"]["events"] = [
            e.event_type
            for e in s.scalars(
                select(db.AutomationEvent)
                .where(db.AutomationEvent.job_id == runner.id)
                .order_by(db.AutomationEvent.id)
            )
        ]
        return p.record["agent"]


@sample(
    "durable-calls",
    "high",
    "A rebuilt runner cannot reopen a consumed two-call task budget. The API and durable SQL token balances agree.",
    group="runner",
)
async def durable(p):
    job = job_for_agent(max_calls=2)
    r = AgentRunner(job, "test-lease")
    p.send(ok(), ok(), ok())
    a = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
    r2 = AgentRunner(job, "test-lease")
    b = await p.outcome(r2.ask_model("route", PAYLOAD, Verdict))
    c = await p.outcome(r2.ask_model("route", PAYLOAD, Verdict))
    fields = attach(p, r2)
    return (
        (a, b, c) == (2025, 2025, "ModelCallBudgetExceeded")
        and p.path == ["groq"] * 2
        and fields["model_calls"] == 2
        and fields["remaining_model_calls"] == 0
        and fields["remaining_tokens"] == 20000 - 118
        and p.row("groq")[:2] == [2, 118]
    )


@sample(
    "task-overspend-stop",
    "high",
    "An oversized provider usage receipt blocks the next task request, with zero remaining tokens in the API.",
    group="runner",
)
async def overspend(p):
    r = AgentRunner(job_for_agent(limit=3000), "test-lease")
    p.send(ok(usage={"prompt_tokens": 3000, "completion_tokens": 20}), ok())
    a = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
    b = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
    fields = attach(p, r)
    return (
        a == 2025
        and b == "ModelBudgetExceeded"
        and len(p.calls) == 1
        and fields["remaining_tokens"] == 0
        and p.row("groq")[1] == 3020
        and p.row("openrouter")[0] == 0
    )


@sample(
    "budget-concurrent-single-call",
    "high",
    "Independent callers under the same lease cannot each admit against one remaining call.",
    group="runner",
)
async def concurrent(p):
    job = job_for_agent(max_calls=1)
    r1, r2 = AgentRunner(job, "test-lease"), AgentRunner(job, "test-lease")
    p.send(ok(), ok())
    values = await asyncio.gather(*(p.outcome(r.ask_model("route", PAYLOAD, Verdict)) for r in [r1, r2]))
    fields = attach(p, r1)
    return (
        set(values) == {2025, "ModelCallBudgetExceeded"}
        and len(p.calls) == 1
        and fields["model_calls"] == 1
        and p.row("groq")[:2] == [1, 59]
    )


@sample(
    "agent-cancel-before-admit",
    "high",
    "No new provider request when cancellation is already durable as admission starts.",
    group="control",
)
async def cancel_before(p):
    r = AgentRunner(job_for_agent(), "test-lease")
    with db.transaction() as s:
        s.get(db.Job, r.id).cancel_requested = True
    p.send(ok())
    answer = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
    fields = attach(p, r)
    return answer != 2025 and not p.calls and fields["model_calls"] == 0 and p.row("groq")[0] == 0


def interrupt_handoff(kind):
    @sample(
        "agent-" + kind + "-handoff",
        "high",
        "A committed " + kind + " and closed gate during the primary must prevent a second dispatch.",
        group="control",
    )
    async def handoff(p):
        r = AgentRunner(job_for_agent(), "test-lease")

        async def interrupt(req):
            with db.transaction() as s:
                row = s.get(db.Job, r.id)
                if kind == "cancel":
                    row.cancel_requested = True
                else:
                    row.pause_requested = True
                    row.status = "paused"
            r.gate.clear()
            return error(422, message="bad format")

        p.send(interrupt, ok())
        op = asyncio.create_task(p.outcome(r.ask_model("route", PAYLOAD, Verdict)))
        try:
            await asyncio.wait_for(asyncio.shield(op), timeout=1)
        except TimeoutError:
            op.cancel()
            await asyncio.gather(op, return_exceptions=True)
        fields = attach(p, r)
        return p.path == ["groq"] and fields["model_calls"] == 1 and p.row("openrouter")[0] == 0


interrupt_handoff("cancel")
interrupt_handoff("pause")


@sample(
    "event-interruption",
    "high",
    "Local event persistence failure does not trigger any fallback after an issued request.",
    group="runner",
)
async def fail_event(p):
    def fail(event):
        raise ValueError("fixture event transaction")

    p.client.on_provider_event = fail
    p.send(error(400, message="unsupported response_format"), ok())
    x = await p.invoke()
    return x == "ModelAccountingError" and len(p.calls) == 1 and len(p.settlements) <= 1


@sample(
    "settlement-error-direct",
    "high",
    "A local SQL settlement failure cannot trigger a second dispatch inside ModelClient.",
    group="runner",
)
async def direct_error(p):
    p.send(ok(), ok())
    with patch.object(quota, "settle", side_effect=TimeoutError("fixture timeout")):
        x = await p.invoke()
    return x == "ModelAccountingError" and len(p.calls) == 1 and not p.settlements


@sample(
    "settlement-error-through-runner",
    "high",
    "A local SQL settlement failure cannot trigger a new partial verification request from the outer AgentRunner.",
    group="runner",
)
async def nested_error(p):
    r = AgentRunner(job_for_agent(), "test-lease")
    r.research_mode = True
    r.controller = SimpleNamespace(tabs={}, active="a")
    r.memory["evidence"] = [
        {"id": "test1", "quote": "The invitation is dated 2025.", "url": "http://127.0.0.1/date"}
    ]

    async def execute_no_browser(page, context):
        payload = dict(PAYLOAD, success_criteria=[INPUT], evidence=r.memory["evidence"], claims=[])
        await r.ask_model("verify", payload, Verification)

    r.execute_steps = execute_no_browser
    original = quota.settle
    calls = 0

    def once(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("fixture timeout")
        return original(*args)

    body = dict(
        checks=[{"met": False, "criterion": INPUT, "evidence_ids": []}],
        explanation="insufficient",
        complete=False,
    )
    p.send(ok(content=json.dumps(body)), ok(content=json.dumps(body)))
    with patch.object(quota, "settle", once):
        x = await p.outcome(r.execute_page(None, None))
    fields = attach(p, r)
    return x == "ModelAccountingError" and len(p.calls) == 1 and fields["model_calls"] == 1


@sample(
    "agent-failure-metrics",
    "medium",
    "When failover succeeds and the agent checkpoints, the task API shows one failure and two calls without returned content.",
    group="runner",
)
async def api_metrics(p):
    r = AgentRunner(job_for_agent(), "test-lease")
    p.send(ok(content=MARKER), ok())
    x = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
    await r.checkpoint(SimpleNamespace(tabs={}, active="a"))
    fields = attach(p, r)
    return (
        x == 2025
        and fields["model_calls"] == 2
        and fields["failure_count"] == 1
        and not fields["marker_in_api"]
        and fields["last_provider"] == "openrouter"
        and "model_fallback" in fields["events"]
    )


def paid_research(p, ceiling):
    from app.research.runner import ResearchRunner

    budget = ResearchBudget(seconds=60, requests=0, pages=0, rounds=0, calls=3, tokens=ceiling, browsers=0)
    with db.transaction() as s:
        now = time.time()
        conversation = db.ResearchConversation(owner="fixtures")
        s.add(conversation)
        job = db.Job(
            owner="fixtures",
            job_type="research",
            status="running",
            snapshot={"research_context": {"country": None, "freshness": None, "unresolved": False}},
            started_at=now,
            lease_until=now + 120,
            lease_token="test-lease",
        )
        s.add(job)
        s.flush()
        s.add(
            db.ResearchTask(
                job_id=job.id,
                conversation_id=conversation.id,
                question={"question": INPUT, "mode": "direct"},
                mode="direct",
                intent="direct",
                budget=budget.model_dump(),
            )
        )
    r = ResearchRunner(job.id, "test-lease")
    engine = Research(
        r.owner,
        r.question,
        r.mode,
        r.intent,
        r.budget,
        time.monotonic() + 60,
        r.history,
        r.publish,
        r.gate,
        usage=r.usage,
        charge=r.charge,
        context=r.context,
        conversation=r.conversation,
        model=p.client,
    )
    return r, engine


def test_research_accounting(name, ceiling, code):
    @sample(
        name,
        "high" if ceiling < 2000 else "medium",
        "Definite input rejection leaves one attempted call, zero tokens for that attempt, and enough capacity for a valid backup. SQL and research balances agree.",
        group="research",
    )
    async def test(p):
        from app.research.contracts import Direct
        from app.research.service import DIRECT

        runner, research = paid_research(p, ceiling)
        p.send(
            error(code, message="invalid request parameter"),
            ok(content=json.dumps({"answer": "Invitation dated 2025."})),
        )
        value = await p.outcome(research.ask("research_direct", DIRECT, Direct, dict(PAYLOAD)))
        with db.Session() as s:
            durable = s.get(db.ResearchTask, runner.id).usage
        p.record.update(
            research_durable=durable,
            research_tokens=research.token_count,
            metric_tokens=research.metrics["prompt_tokens"] + research.metrics["completion_tokens"],
        )
        return (
            value == "Direct"
            and durable["tokens_charged"] == 59
            and durable["model_calls"] == 2
            and p.row("groq")[:2] == [1, 0]
            and p.row("openrouter")[:2] == [1, 59]
            and research.token_count == 59
        )


test_research_accounting("research-rejection-ample", 5000, 400)
test_research_accounting("research-rejection-tight", 1550, 422)


@sample(
    "cancel-during-shared-admission",
    "medium",
    "Cancellation with no HTTP dispatch or task admission cannot consume the sole shared RPM after the SQL worker drains.",
    group="control",
)
async def cancelled_shared_admit(p):
    import threading

    config("groq", ai_provider_rpm=1)
    real = quota.reserve
    loop = asyncio.get_running_loop()
    committed = asyncio.Event()
    release = threading.Event()

    def in_thread(*args):
        receipt = real(*args)
        loop.call_soon_threadsafe(committed.set)
        if not release.wait(5):
            raise AssertionError("test did not unblock the SQL worker")
        return receipt

    p.send(ok())
    with patch.object(quota, "reserve", in_thread):
        task = asyncio.create_task(p.invoke())
        await asyncio.wait_for(committed.wait(), 2)
        task.cancel()
        release.set()
        x = await task
    executor = active_io.get()
    if executor.pending:
        await asyncio.gather(*tuple(executor.pending), return_exceptions=True)
    p.record["after_cancel_row"] = p.row("groq")
    clean = not p.calls and not p.admissions
    y = await p.invoke(client=p.new())
    return clean and x == "CancelledError" and p.record["after_cancel_row"] == [0, 0, 0] and y == 2025


@sample(
    "cancel-in-flight",
    "high",
    "Cancellation after dispatch retains one reservation exactly once. No fallback request.",
    group="control",
)
async def cancel_wire(p):
    started = asyncio.Event()

    async def block(req):
        started.set()
        await asyncio.Event().wait()

    p.send(block, ok())
    task = asyncio.create_task(p.invoke())
    await started.wait()
    task.cancel()
    outcome = await task
    return (
        outcome == "CancelledError"
        and p.path == ["groq"]
        and len(p.settlements) == 1
        and p.retained()
        and p.client.usage_totals["estimated_input"] == p.admissions[0]["prompt"]
    )


@sample(
    "cancel-in-settlement",
    "high",
    "Cancellation in a settlement callback cannot add a second estimated debit or dispatch.",
    group="control",
)
async def cancel_settle(p):
    started = asyncio.Event()

    async def block(*args):
        value = p.account(*args)
        if not args[3]:
            started.set()
            await asyncio.Event().wait()
        return value

    p.send(ok(), ok())
    task = asyncio.create_task(p.invoke(charge=block))
    await started.wait()
    task.cancel()
    outcome = await task
    return (
        outcome == "CancelledError"
        and p.path == ["groq"]
        and p.settlements == [[1, 51, 8]]
        and p.row("groq") == [1, 59, 0]
        and p.client.usage_totals["estimated_input"] == 0
    )


@sample(
    "call-budget-before-wire",
    "high",
    "Permanent call-limit rejection refunds shared admissions and stops before network.",
    group="control",
)
async def exhausted(p):
    def deny(*args):
        raise model.ModelCallBudgetExceeded("fixture limit")

    return (
        await p.invoke(charge=deny) == "ModelCallBudgetExceeded" and not p.calls and p.row("groq") == [0, 0, 0]
    )


@sample(
    "deadline-after-admission",
    "medium",
    "A task deadline reached during pre-wire admission refunds shared RPM and TPM and settles once with zero tokens.",
    group="control",
)
async def late(p):
    current = [100.0]

    def advance(*args):
        if args[3]:
            current[0] += 9
        return p.account(*args)

    with patch.object(model, "time", SimpleNamespace(monotonic=lambda: current[0])):
        x = await p.invoke(timeout=7, charge=advance)
    return (
        x == "ModelDeadlineExceeded"
        and not p.calls
        and p.row("groq") == [0, 0, 0]
        and p.settlements == [[1, 0, 0]]
    )


@sample(
    "ambiguous-network",
    "high",
    "An issued transport timeout retains the estimate, fails over, and records one request at each provider.",
    group="accounting",
)
async def read_timeout(p):
    p.send(httpx.ReadTimeout(MARKER), ok())
    return (
        await p.invoke() == 2025
        and p.path == ["groq", "openrouter"]
        and len(p.settlements) == 2
        and p.retained()
        and p.row("openrouter") == [1, 59, 0]
        and MARKER not in json.dumps(p.events)
    )


@sample(
    "ambiguous-server",
    "high",
    "Server 502 retains one estimate, then only the backup's reported usage is added.",
    group="accounting",
)
async def server(p):
    p.send(http(502, MARKER), ok())
    return (
        await p.invoke() == 2025
        and p.path == ["groq", "openrouter"]
        and len(p.settlements) == 2
        and p.retained()
        and p.client.usage_totals["reported_input"] == 51
        and MARKER not in json.dumps(p.events)
    )


@sample(
    "permanent-auth",
    "high",
    "A 401 keeps its RPM, refunds token estimate, never reopens on this client, and allows a clean new task.",
    group="accounting",
)
async def auth(p):
    p.send(http(401, MARKER), ok(), ok(), ok())
    a = await p.invoke()
    first = p.row("groq")
    p.client.active_provider_index = 0
    b = await p.invoke()
    c = await p.invoke(client=p.new())
    return (
        a == b == c == 2025
        and p.path == ["groq", "openrouter", "openrouter", "groq"]
        and first == [1, 0, 0]
        and MARKER not in json.dumps(p.events)
    )


@sample(
    "delay-longest-exhausted",
    "high",
    "An exhausted token window on a 429 outranks a shorter Retry-After and request window, including for a fresh client.",
    group="quota",
)
async def longest(p):
    p.send(
        http(
            429,
            MARKER,
            {
                "retry-after": "7",
                "x-ratelimit-remaining-requests": "0",
                "x-ratelimit-reset-requests": "1m",
                "x-ratelimit-remaining-tokens": "0",
                "x-ratelimit-reset-tokens": "2m17s",
            },
        ),
        ok(),
        ok(),
    )
    first = await p.invoke()
    second = await p.invoke(client=p.new())
    return (
        first == second == 2025
        and p.path == ["groq", "openrouter", "openrouter"]
        and p.row("groq") == [1, 0, 137]
    )


@sample(
    "rpm-on-rejection",
    "high",
    "A 413 rejection does not restore the spent request. The one-RPM ceiling forces fallback instead of a second primary dispatch.",
    group="quota",
)
async def payload_too_big(p):
    config(ai_provider_rpm=1)
    p.send(http(413, "rejected"), ok())
    a = await p.invoke(payload={**PAYLOAD, "current_page": {"text": "invitation " * 450}})
    return (
        a == 2025
        and p.path == ["groq", "openrouter"]
        and p.row("groq") == [1, 0, 0]
        and p.settlements[0] == [1, 0, 0]
    )


def race(name, rpm, tpm):
    @sample(
        name,
        "high",
        "Twelve contenders sharing a SQLite provider row admit exactly three 100-token claims, with no lost debits.",
        group="quota",
    )
    async def many(p):
        from app.concurrency import database_call

        key = quota.identity("https://127.0.0.1:9031/v1", "fixture-a")
        results = await asyncio.gather(
            *(database_call(quota.reserve, key, 100, rpm, tpm) for _ in range(12)), return_exceptions=True
        )
        p.record["accepted"] = sum(isinstance(x, tuple) for x in results)
        p.record["denied"] = sum(isinstance(x, quota.QuotaBlocked) for x in results)
        return p.record["accepted"] == 3 and p.record["denied"] == 9 and p.row("groq") == [3, 300, 0]


race("concurrent-rpm", 3, 0)
race("concurrent-tpm", 0, 301)


@sample(
    "clock-rollback",
    "high",
    "Earlier wall-clock readings cannot reopen a depleted later minute across workers.",
    group="quota",
)
async def rollback(p):
    key = quota.identity("https://127.0.0.1:9031/v1", "fixture-a")
    quota.reserve(key, 200, 1, 0, now=121)
    try:
        quota.reserve(key, 100, 1, 0, now=119)
        p.record["earlier_allowed"] = True
    except quota.QuotaBlocked as exc:
        p.record["earlier_allowed"] = False
        p.record["retry"] = exc.retry_after
    return not p.record["earlier_allowed"] and p.row("groq") == [1, 200, 0]


@sample(
    "old-window-refunds",
    "high",
    "Prior-window releases and settlements cannot subtract debits from a fresh minute.",
    group="quota",
)
async def stale(p):
    key = quota.identity("https://127.0.0.1:9031/v1", "fixture-a")
    a = quota.reserve(key, 200, 0, 0, now=110)
    b = quota.reserve(key, 200, 0, 0, now=111)
    quota.reserve(key, 250, 0, 0, now=121)
    quota.settle(key, a, 50)
    quota.release(key, b)
    return p.row("groq") == [1, 250, 0]


@sample(
    "worker-retry-ceiling",
    "high",
    "After a simulated disconnect and requeue, a reclaimed task must retain the first attempt's durable call limit.",
    group="worker",
)
async def worker_retry(p):
    from app import worker

    job = job_for_agent(max_calls=1)
    runners = []

    async def before_disconnect(r):
        runners.append(r)
        await r.ask_model("route", PAYLOAD, Verdict)
        raise worker.BrowserCrashed("simulated disconnect only")

    p.send(ok(), ok())
    with patch.object(AgentRunner, "run", before_disconnect):
        await worker.execute(job, "test-lease", active_io.get())
        with db.transaction() as s:
            row = s.get(db.Job, job)
            p.record["first_status"] = row.status
            p.record["retries"] = row.retry_count
            if row.status != "queued":
                return False
            row.status = "running"
            row.lease_token = "new-test-lease"
            row.lease_until = time.time() + 90
        await worker.execute(job, "new-test-lease", active_io.get())
    fields = attach(p, runners[-1])
    return (
        fields["status"] == "failed"
        and len(p.calls) == 1
        and fields["model_calls"] == 1
        and fields["remaining_model_calls"] == 0
    )


@sample(
    "worker-terminal-event-count",
    "medium",
    "Two persisted provider failure events at terminal worker failure must be reflected in task_output even without a later checkpoint.",
    group="worker",
)
async def worker_api(p):
    from app import worker

    job = job_for_agent()
    runners = []

    async def before_error(r):
        runners.append(r)
        await r.ask_model("route", PAYLOAD, Verdict, wait_for_provider=False)

    p.send(error(422, message=MARKER), error(422, message=MARKER))
    with patch.object(AgentRunner, "run", before_error):
        await worker.execute(job, "test-lease", active_io.get())
    fields = attach(p, runners[-1])
    return (
        fields["status"] == "failed"
        and len(p.calls) == 2
        and fields["model_calls"] == 2
        and not fields["marker_in_api"]
        and fields["failure_count"] == fields["events"].count("model_provider_unavailable") == 2
    )


MODEL = "openai/gpt-oss-20b"


def reviewed(
    names=("groq", "openrouter"),
    *,
    cfg=None,
    mode="fixture",
    expiry=4102444800,
    complexity="simple",
    unsafe=0,
    better=24,
    cost=28,
    latency=900,
    visual=False,
    digest=None,
    approved=True,
):
    cfg = cfg or settings()
    signature = routing_signature(cfg, "route", Verdict, request_system("route", PAYLOAD), visual=visual)
    baseline, peer = names
    first = dict(provider=baseline, verified=20, false_successes=0, p95_ms=1100, mean_cost_microusd=29)
    second = dict(
        provider=peer, verified=better, false_successes=unsafe, p95_ms=latency, mean_cost_microusd=cost
    )
    return RoutingReview(
        version=1,
        approved=approved,
        revision=7,
        expires_at=expiry,
        mode=mode,
        complexity=complexity,
        purpose="route",
        dataset_sha256="1" * 64,
        report_sha256="2" * 64,
        configuration_sha256=digest or signature,
        samples=25,
        scores=[first, second],
    )


@sample(
    "review-promotion",
    "high",
    "Unique, current, safer and faster eligible peer is promoted only for the approved purpose and charged as the primary.",
    group="routing",
)
async def promote(p):
    cfg = settings()
    cfg.ai_routing_reviews = (reviewed(),)
    p.send(ok(), ok())
    a = await p.invoke()
    b = await p.invoke("verify")
    return (
        a == b == 2025
        and p.path == ["openrouter", "groq"]
        and p.admissions[0]["primary"]
        and p.admissions[0]["route"] == "evaluated"
        and not p.client.fallback_active
    )


@sample(
    "reviewed-correction",
    "high",
    "A promoted peer remains a primary during a compatibility correction and does not change unrelated task routing.",
    group="routing",
)
async def corrected_peer(p):
    settings().ai_routing_reviews = (reviewed(),)
    p.send(error(422, message="unsupported response_format"), ok(), ok())
    first = await p.invoke()
    second = await p.invoke("verify")
    return (
        first == second == 2025
        and p.path == ["openrouter", "openrouter", "groq"]
        and p.formats == ["json_schema", "json_object", "json_schema"]
        and all(x["primary"] for x in p.admissions)
        and not p.client.fallback_active
    )


def untrusted_review(name, change=None, **kw):
    @sample(
        "review-reject-" + name,
        "high",
        "Do not promote a peer with " + name.replace("-", " ") + ".",
        group="routing",
    )
    async def rejected(p):
        cfg = settings()
        review = reviewed(**kw)
        cfg.ai_routing_reviews = (review,)
        if change:
            change(cfg, review)
        p.send(ok())
        return await p.invoke() == 2025 and p.path == ["groq"] and p.admissions[0]["route"] is None


untrusted_review("false-success", unsafe=1)
untrusted_review("unknown-cost-at-tie", better=20, cost=None)
untrusted_review("higher-cost-at-tie", better=20, cost=31)
untrusted_review("bad-p95", latency=12000)
untrusted_review("wrong-mode", mode="live")
untrusted_review("expired-approval", expiry=1500000000)
untrusted_review("duplicate-approval", lambda c, r: setattr(c, "ai_routing_reviews", (r, r)))
untrusted_review("wrong-complexity", complexity="complex")
untrusted_review("different-signature", digest="f" * 64)
untrusted_review("changed-tpm", lambda c, r: setattr(c, "ai_provider_tpm", 5000))
untrusted_review("changed-rpm", lambda c, r: setattr(c, "ai_provider_rpm", 5))


@sample(
    "review-private-chain",
    "high",
    "A review cannot promote a cloud backup within a chain containing a local model.",
    group="routing",
)
async def private_chain(p):
    cfg = config("groq,openrouter,local")
    cfg.ai_routing_reviews = (reviewed(),)
    p.send(ok())
    return await p.invoke() == 2025 and p.path == ["groq"] and p.admissions[0]["route"] is None


@sample(
    "visual-rank-compatibility",
    "medium",
    "Visual ranking refuses a promoted peer without multimodal support.",
    group="routing",
)
async def visual_rank(p):
    from app.agent.provider_routing import reviewed_order

    cfg = config("google,openrouter", ai_model="gemini-fixture")
    cfg.ai_routing_reviews = (reviewed(("google", "openrouter"), visual=True),)
    ordered, selection = reviewed_order(
        cfg,
        [0, 1],
        "route",
        PAYLOAD,
        Verdict,
        request_system("route", PAYLOAD),
        visual=True,
        available_ms=10000,
    )
    p.record.update(ordered=ordered, chosen=selection)
    return ordered == [0, 1] and not selection


@sample(
    "filtered-baseline",
    "high",
    "After a non-chat primary is filtered out, compare only against the first eligible baseline and open eligible clients only.",
    new=True,
    group="routing",
)
async def filtered(p):
    cfg = config("groq,openrouter,google", ai_wire_profiles={"groq:" + MODEL: {"family": "embedding"}})
    cfg.ai_routing_reviews = (reviewed(("openrouter", "google")),)
    p.send(ok())
    return (
        await p.invoke() == 2025
        and p.path == ["google"]
        and p.opens[0]["names"] == ["openrouter", "google"]
        and p.admissions[0]["primary"]
        and p.admissions[0]["route"] == "evaluated"
    )


@sample(
    "filtered-ineligible-score",
    "high",
    "A high score for a filtered deployment cannot choose the next peer or permit opening its client.",
    new=True,
    group="routing",
)
async def excluded_score(p):
    cfg = config("groq,openrouter,google", ai_wire_profiles={"groq:" + MODEL: {"allowed_purposes": ["verify"]}})
    cfg.ai_routing_reviews = (reviewed(("groq", "google")),)
    p.send(ok())
    return (
        await p.invoke() == 2025
        and p.path == ["openrouter"]
        and p.opens[0]["names"] == ["openrouter", "google"]
        and p.admissions[0]["primary"]
        and p.admissions[0]["route"] == "capability"
    )


@sample(
    "local-purpose-denial",
    "high",
    "A cloud-only chain refuses a local-only purpose before client construction or ledger admission.",
    new=True,
    group="privacy",
)
async def local_only_no_local(p):
    config(ai_local_only_purposes=("verify",))
    x = await p.invoke("verify")
    return x == "ModelProvidersUnavailable" and not p.opens and not p.admissions and not p.calls


@sample(
    "local-purpose-isolation",
    "high",
    "Only the loopback deployment opens for the restricted purpose. The next unrestricted purpose still uses the primary.",
    new=True,
    group="privacy",
)
async def local_only(p):
    config("groq,openrouter,local", ai_local_only_purposes=("verify",))
    p.send(ok(), ok())
    a = await p.invoke("verify")
    b = await p.invoke("route")
    return (
        a == b == 2025
        and p.path == ["local", "groq"]
        and p.opens[0]["names"] == ["local"]
        and p.opens[0]["local"] == [True]
        and not p.admissions[0]["primary"]
        and not p.client.fallback_active
    )


@sample(
    "local-only-no-remote-recovery",
    "high",
    "No cloud handoff if the only local endpoint returns malformed data.",
    new=True,
    group="privacy",
)
async def local_malformed(p):
    config("groq,openrouter,local", ai_local_only_purposes=("research_direct",))
    p.send(ok(content="unexpected"), ok())
    x = await p.invoke("research_direct")
    return x == "ModelProvidersUnavailable" and p.path == ["local"] and p.opens[0]["local"] == [True]


@sample(
    "legacy-handoff-is-one-way",
    "high",
    "A failed primary with an established legacy local handoff cannot reopen if the local provider disallows the next purpose.",
    new=True,
    group="privacy",
)
async def legacy(p):
    config(
        "",
        ai_fallback_provider="local",
        ai_wire_profiles={"local:fixture-private": {"allowed_purposes": ["verify"]}},
    )
    p.send(http(502, "bad"), ok(), ok())
    first = await p.invoke("verify")
    second = await p.invoke()
    return (
        first == 2025
        and second == "ModelProvidersUnavailable"
        and p.path == ["groq", "local"]
        and len(p.opens) == 1
    )


@sample(
    "invalid-local-endpoint",
    "high",
    "Reject DNS aliases and nonprivate addresses for restricted local purposes during settings validation.",
    new=True,
    group="privacy",
)
async def invalid_endpoint(p):
    rejected = []
    for value in ("http://localhost:9999/v1", "https://203.0.113.10/v1", "https://[2001:db8::6]/v1"):
        try:
            config("local", ai_local_only_purposes=("verify",), ai_base_url=value)
        except ValidationError:
            rejected.append(True)
        else:
            rejected.append(False)
    p.record["rejected"] = rejected
    return all(rejected) and not p.opens


@sample(
    "disabled-model",
    "high",
    "A disabled deployment never opens a client or consumes an admission.",
    group="privacy",
)
async def disabled(p):
    config("", ai_provider="disabled")
    return await p.invoke() == "ModelError" and not p.opens and not p.admissions


@sample(
    "response-health-digest",
    "high",
    "A malformed answer cools only its exact purpose and schema. Fresh callers with different wire contracts remain usable.",
    group="cache",
)
async def fresh_contract(p):
    from pydantic import create_model

    peer = create_model("Verdict", __module__=Verdict.__module__, year=(int, ...), confidence=(int, 0))
    p.send(ok(content="bad"), ok(), ok(), ok(), ok())
    a = await p.invoke()
    b = await p.invoke(client=p.new())
    c = await p.invoke(client=p.new(), schema=peer)
    d = await p.invoke(client=p.new(), kind="verify")
    return (
        a == b == d == 2025
        and c == "Verdict"
        and p.path == ["groq", "openrouter", "openrouter", "groq", "groq"]
    )


@sample(
    "bounded-capability-adaptation",
    "medium",
    "A confirmed 422 incompatibility is remembered only in its capability scope. A different endpoint uses strict JSON.",
    group="cache",
)
async def adapt(p):
    p.send(error(422, message="unsupported response_format"), ok(), ok(), ok())
    a = await p.invoke()
    b = await p.invoke(client=p.new())
    config(groq_base_url="https://127.0.0.1:9031/v2")
    c = await p.invoke(client=p.new())
    return (
        a == b == c == 2025
        and p.formats == ["json_schema", "json_object", "json_object", "json_schema"]
        and all(q["in_prompt"] == (q["fmt"] == "json_object") for q in p.calls)
    )


@sample(
    "different-objectives",
    "high",
    "An unrelated task using the same contract neither reuses old content nor receives a cached answer.",
    group="cache",
)
async def objective_distinct(p):
    p.send(ok(year=2025), ok(year=2026))
    a = await p.invoke()
    second = "Read the publication year of the second catalogue."
    b = await p.invoke(client=p.new(), payload={"objective": second})
    return (
        a == 2025
        and b == 2026
        and len(p.calls) == 2
        and p.sequence[1]["objective"] == second
        and INPUT not in json.dumps(p.sequence[1])
    )


@sample(
    "viewport-deduplication",
    "medium",
    "Avoid repeating identical visible and viewport text while retaining the original observation and a deduplication flag.",
    group="efficiency",
)
async def viewport(p):
    text = "The invitation was written in 2025. " * 60
    page = {"text": text, "viewport_text": text, "url": "http://127.0.0.1/"}
    p.send(ok())
    a = await p.invoke(payload=dict(PAYLOAD, current_page=page))
    packed = p.sequence[0]["current_page"]
    p.record.update(
        packed_body_text=len(packed["text"]),
        packed_viewport=len(packed.get("viewport_text") or ""),
        same_viewport=packed.get("viewport_matches_text"),
    )
    return (
        a == 2025
        and page["viewport_text"] == text
        and packed["text"] == text
        and not packed.get("viewport_text")
        and packed.get("viewport_matches_text")
    )


@sample(
    "narrow-tpm",
    "medium",
    "Fit a page into a narrow configured TPM window without losing the immutable objective, or charging multiple calls.",
    group="efficiency",
)
async def compress(p):
    config("groq", ai_provider_tpm=1450)
    page = {"text": "An invitation dated 25 January 2025. " * 240, "url": "http://127.0.0.1/"}
    p.send(ok())
    x = await p.invoke(payload=dict(PAYLOAD, current_page=page))
    return (
        x == 2025
        and len(p.calls) == 1
        and p.reserved <= 1450
        and p.calls[0]["objective_ok"]
        and "25 January 2025" in p.sequence[0]["current_page"]["text"]
    )


@sample(
    "immovable-tpm",
    "high",
    "An immutable objective larger than the entire TPM ceiling does not dispatch and cannot consume a quota reservation.",
    group="efficiency",
)
async def immutable(p):
    config("groq", ai_provider_tpm=800)
    p.send(ok())
    x = await p.invoke(payload={"objective": "A required archival collection identifier. " * 120})
    return x == "ModelProvidersUnavailable" and not p.calls and not p.admissions and p.row("groq") == [0, 0, 0]


@sample(
    "strict-profile-ceiling",
    "high",
    "The tighter deployment profile can cap output and suppress schema and reasoning parameters.",
    group="efficiency",
)
async def profile(p):
    config(
        ai_wire_profiles={"groq:" + MODEL: {"response": "prompt", "max_output_tokens": 301, "reasoning": "off"}}
    )
    p.send(ok())
    return (
        await p.invoke() == 2025
        and p.calls[0]["output"] == 301
        and p.formats == ["prompt"]
        and p.calls[0]["in_prompt"]
        and not p.calls[0]["reasoning"]
    )


@sample(
    "recency-and-relevance",
    "medium",
    "Retain first, latest and relevant rows when projecting decision history. Preserve every row for verification.",
    group="efficiency",
)
async def relevance(p):
    evidence = [{"id": "e" + str(i), "quote": "Report about minerals."} for i in range(30)]
    evidence[12]["quote"] = "The date on the invitation was 14 June 2025."
    p.send(ok(), ok())
    a = await p.invoke("decide", payload=dict(PAYLOAD, session_memory={"evidence": evidence}))
    b = await p.invoke("verify", payload=dict(PAYLOAD, evidence=evidence))
    ids = [e["id"] for e in p.sequence[0]["session_memory"]["evidence"]]
    p.record.update(selected_evidence=ids, verification_count=len(p.sequence[1]["evidence"]))
    return (
        a == b == 2025
        and {"e0", "e12", "e29"}.issubset(ids)
        and len(ids) <= 8
        and p.sequence[1]["evidence"] == evidence
    )


def retry_boundary(name, count, max_calls, success):
    @sample(
        name,
        "medium",
        "Keep the same request through transient outages, wait only with enough task and inference admissions left, and avoid dispatch above either limit.",
        group="runner",
    )
    async def check(p):
        import app.agent.runner as runner_module

        providers = ",".join(["groq", "openrouter", "google", "nvidia"][:count])
        config(providers)
        job = job_for_agent(max_calls=max_calls)
        r = AgentRunner(job, "test-lease")
        p.send(*(http(503, "fixture") for _ in range(count)), ok())
        delays = []
        clock = [1400.0]

        async def advance(delta):
            delays.append(delta)
            clock[0] += delta + 0.01

        with (
            patch.object(runner_module, "asyncio", SimpleNamespace(timeout=asyncio.timeout, sleep=advance)),
            patch.object(model, "time", SimpleNamespace(monotonic=lambda: clock[0])),
            patch.object(quota, "time", SimpleNamespace(time=lambda: stamp + clock[0] - 1400)),
        ):
            answer = await p.outcome(r.ask_model("route", PAYLOAD, Verdict))
        p.record["model_wait_delays"] = delays
        fields = attach(p, r)
        if success:
            return (
                answer == 2025
                and len(delays) == 1
                and len(p.calls) == count + 1
                and fields["model_calls"] == count + 1
                and all(x["objective_ok"] for x in p.calls)
                and fields["events"].count("model_waiting") == 1
            )
        return (
            answer != 2025
            and not delays
            and len(p.calls) == count
            and fields["model_calls"] == count
            and fields["events"].count("model_waiting") == 0
        )


retry_boundary("temporary-outage-recovery", 2, 6, True)
retry_boundary("no-wait-after-task-limit", 2, 2, False)
retry_boundary("no-wait-after-inference-limit", 4, 6, False)


@sample(
    "worker-acknowledged-pause",
    "high",
    "The real worker may only issue a backup once it has acknowledged resumption after a pause during a failed primary.",
    group="worker",
)
async def worker_pause(p):
    from app import worker

    job = job_for_agent()
    runners = []
    observed = []
    resume_tasks = []
    backup_started = asyncio.Event()

    async def run_model(r):
        runners.append(r)
        await r.ask_model("route", PAYLOAD, Verdict)

    async def resume():
        try:
            await asyncio.wait_for(backup_started.wait(), timeout=0.9)
        except TimeoutError:
            pass
        with db.transaction() as s:
            s.get(db.Job, job).pause_requested = False

    async def interrupt(req):
        with db.transaction() as s:
            s.get(db.Job, job).pause_requested = True
        async with asyncio.timeout(3):
            while True:
                with db.Session() as s:
                    if s.get(db.Job, job).status == "paused":
                        break
                await asyncio.sleep(0.01)
        observed.append(["paused", runners[0].gate.is_set()])
        resume_tasks.append(asyncio.create_task(resume()))
        return error(422, message="bad input")

    async def backup(req):
        backup_started.set()
        with db.Session() as s:
            observed.append([s.get(db.Job, job).status, runners[0].gate.is_set()])
        return ok()

    p.send(interrupt, backup)
    with patch.object(AgentRunner, "run", run_model):
        await worker.execute(job, "test-lease", active_io.get())
    await asyncio.gather(*resume_tasks)
    p.record["control_at_end_of_primary_and_start_of_backup"] = observed
    attach(p, runners[-1])
    return observed == [["paused", False], ["running", True]]


def research_interruption(kind):
    @sample(
        "research-" + kind + "-handoff",
        "high",
        "Research must avoid a new dispatch on a committed " + kind + " during a failed primary.",
        group="research",
    )
    async def handoff(p):
        from app.research.contracts import Direct
        from app.research.service import DIRECT

        r, rs = paid_research(p, 5000)

        async def interrupt(req):
            with db.transaction() as s:
                job = s.get(db.Job, r.id)
                if kind == "pause":
                    job.pause_requested = True
                    job.status = "paused"
                else:
                    job.cancel_requested = True
            r.gate.clear()
            return error(422, message="invalid")

        p.send(interrupt, ok(content=json.dumps({"answer": "Invitation dated 2025."})))
        future = asyncio.create_task(p.outcome(rs.ask("research_direct", DIRECT, Direct, dict(PAYLOAD))))
        try:
            await asyncio.wait_for(asyncio.shield(future), timeout=0.8)
        except TimeoutError:
            future.cancel()
            await asyncio.gather(future, return_exceptions=True)
        with db.Session() as s:
            p.record["research_durable"] = s.get(db.ResearchTask, r.id).usage
        return p.path == ["groq"] and p.row("openrouter")[0] == 0


research_interruption("cancel")
research_interruption("pause")


def extraction_job(*, crawl=False):
    from app.browser import Runner

    identifier = job_for_agent()
    definition = {"fields": {"Year": {"method": "ai"}}, "ai_instructions": "Extract the year only."}
    options = {"ai_fallback": False, "ai_max_tokens": 10000}
    with db.transaction() as s:
        job = s.get(db.Job, identifier)
        if crawl:
            s.delete(s.get(db.AgentTask, identifier))
            job.job_type = "crawl"
        schema = db.ExtractionSchema(owner=job.owner, definition=definition, name="fixture", version=1)
        s.add(schema)
        s.flush()
        ds = db.Dataset(
            owner=job.owner, website_id=job.website_id, schema_id=schema.id, name="fixture", options=options
        )
        s.add(ds)
        s.flush()
        s.add(db.ExtractionRun(job_id=job.id, dataset_id=ds.id, schema_id=schema.id))
    r = (Runner if crawl else AgentRunner)(identifier, "test-lease")
    r.extraction_source = "http://127.0.0.1/invitation"
    return r, definition, options


def read_extraction(p, r):
    with db.Session() as s:
        fields = s.get(db.ExtractionRun, r.id).usage
        p.record["extraction"] = {k: v for k, v in fields.items() if k in {"calls", "tokens"}}
        return fields


TEXT = "The invitation was prepared in 2025."


def field_reply():
    return ok(content=json.dumps({"values": {"Year": {"value": "2025", "quote": TEXT}}}))


@sample(
    "extraction-double-ledger",
    "high",
    "Agent extraction and provider ledgers agree after an input rejection followed by an evidence-backed answer.",
    group="extraction",
)
async def extraction_shared(p):
    from app.extraction.service import enrich

    r, definition, options = extraction_job()
    p.send(error(422, message="invalid request"), field_reply())
    result = await enrich(r, definition, {}, TEXT, options)
    fields = attach(p, r)
    usage = read_extraction(p, r)
    return (
        result["Year"] == "2025"
        and result["_evidence"]["Year"] == TEXT
        and p.path == ["groq", "openrouter"]
        and usage["calls"] == fields["model_calls"] == 2
        and p.row("groq")[1] == 0
        and p.row("openrouter")[1]
        == usage["tokens"]
        == fields["completion_tokens"] + fields["prompt_tokens"]
        == 59
    )


@sample(
    "extraction-local-only",
    "high",
    "Private extraction opens only the eligible local deployment while retaining exact quote validation and shared budgets.",
    new=True,
    group="extraction",
)
async def extraction_private(p):
    from app.extraction.service import enrich

    config("groq,local", ai_local_only_purposes=("extract",))
    r, definition, options = extraction_job()
    p.send(field_reply())
    result = await enrich(r, definition, {}, TEXT, options)
    fields = attach(p, r)
    usage = read_extraction(p, r)
    return (
        result.get("Year") == "2025"
        and p.opens[0]["names"] == ["local"]
        and p.path == ["local"]
        and fields["model_calls"] == usage["calls"] == 1
        and p.row("local")[1] == usage["tokens"] == 59
    )


@sample(
    "crawl-extraction-cancel",
    "high",
    "Already canceled non-agent extraction may not begin a model dispatch, either on the default provider or a backup.",
    group="extraction",
)
async def extraction_cancel(p):
    from app.extraction.service import enrich

    r, definition, options = extraction_job(crawl=True)
    with db.transaction() as s:
        s.get(db.Job, r.id).cancel_requested = True
    p.send(field_reply())
    await p.outcome(enrich(r, definition, {}, TEXT, options))
    read_extraction(p, r)
    if hasattr(r, "extraction_model"):
        p.clients.append(r.extraction_model)
    return not p.calls and p.row("groq") == [0, 0, 0]


@sample(
    "native-profile-context",
    "low",
    "Native requests stay within the explicit deployment context limit at admission. Record requested native context separately.",
    new=True,
    group="efficiency",
)
async def native(p):
    config("local", ai_ollama_native=True, ai_wire_profiles={"local:" + MODEL: {"context_tokens": 2048}})
    p.send(
        http(
            data={
                "message": {"role": "assistant", "content": json.dumps({"year": 2025})},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 51,
                "eval_count": 8,
            }
        )
    )
    x = await p.invoke()
    return x == 2025 and p.reserved <= 2048 and p.calls[0]["fmt"] == "native" and p.row("local")[1] == 59


async def main():
    async with IOExecutor(3) as executor:
        token = active_io.set(executor)
        for name, sev, rule, new, group, fn in cases:
            with db.transaction() as session:
                session.execute(delete(db.ProviderQuota))
            config()
            capability_registry.registry = capability_registry.CapabilityRegistry()
            p = Probe()
            start = time.perf_counter()
            with patch.object(model, "model_clients", p.transport):
                if new and not candidate:
                    grade = "unsupported"
                else:
                    try:
                        result = await asyncio.wait_for(fn(p), timeout=10)
                        grade = "pass" if result else "fail"
                    except Exception as e:
                        import traceback

                        traceback.print_exc()
                        grade = "harness-error"
                        p.record["harness_error"] = type(e).__name__
            print(
                json.dumps(
                    dict(
                        snapshot=tree,
                        case=name,
                        group=group,
                        severity_if_failed=sev,
                        criterion=rule,
                        grade=grade,
                        elapsed_ms=round(1000 * (time.perf_counter() - start), 3),
                        **p.capture(),
                    ),
                    sort_keys=True,
                    allow_nan=False,
                ),
                flush=True,
            )
        active_io.reset(token)


asyncio.run(main())
db.engine.dispose()
os.chdir("/tmp")
scratch.cleanup()
