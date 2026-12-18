"""Exercise real SQL admission and packing with a scripted local transport."""

import asyncio
import json
import time

import httpx
import pytest
from PIL import Image

from app.agent.model import ModelProvidersUnavailable
from app.agent.model_context import request_estimate
from app.agent.runner import AgentRunner
from app.cognition.memory import embeddings, integration, service
from app.db import AgentMemory, AgentTask, Job, MemoryEntry, ResearchConversation, ResearchTask, Website, transaction
from app.jobs import claim
from app.research.runner import ResearchRunner
from app.research.service import Research
from test_agent import new_task
from test_cloud_failover import Reply, success
from test_memory_experience import OWNER, add
from test_provider_controls import shared
from test_reviewed_routing import chain, cloud  # noqa: F401


GOAL = ("Find the current maintenance office for the Elm River tugboats, including the official "
        "operating name, and cite the latest harbor notice.")
HISTORY = "The Elm River tugboats previously used the Larchwater maintenance office."


@pytest.fixture
def providers(chain, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chain, "agent_memory_enabled", True)
    monkeypatch.setattr(chain, "memory_enabled", True)
    monkeypatch.setattr(chain, "memory_context_tokens", 2400)
    monkeypatch.setattr(chain, "memory_vector_enabled", False)
    return chain


def worker(client, target, *, legacy=False):
    new_task(client, target, GOAL)
    with transaction() as session:
        if legacy:
            session.add(AgentMemory(owner=OWNER, website_id=target["id"], objective=GOAL,
                                    content={"claims": [{"text": HISTORY}]}, expires_at=time.time() + 60))
        else:
            add(session, HISTORY, namespace=target["id"])
    runner = AgentRunner(*claim())
    assert HISTORY in json.dumps(runner.hints)
    return runner, {"objective": GOAL, "historical_hints": runner.hints, "current_page": {"text": "Open the index"}}


def responses(monkeypatch, on_first=None):
    requests = []
    original = httpx.AsyncClient

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1 and on_first:
            return on_first(request)
        return success()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    return requests


def packed(body):
    content = body["messages"][1]["content"]
    return json.loads(content[0]["text"] if isinstance(content, list) else content)


def erase(runner):
    with transaction() as session:
        service.forget(session, service.Scope(OWNER, runner.memory_namespace), [runner.hints[0]["id"]])


@pytest.mark.parametrize("source", ["site", "workspace", "task"])
async def test_revalidating_recalled_hints_preserves_rank_and_retrieval_count(
        client, target, providers, monkeypatch, source):
    runner, payload = worker(client, target)
    with transaction() as session:
        add(session, "The Elm River tugboats use the west landing.")
        add(session, "Elm River tugboats dock near the fish market.", namespace=target["id"],
            access="task", task_id=runner.id)
    hints = (await embeddings.recall(OWNER, target["id"], GOAL, runner.id, lease_token=runner.token))["items"]
    assert len(hints) == 3
    payload["historical_hints"] = hints

    def retrieve_counts(session):
        return [session.get(MemoryEntry, hint["id"]).retrieval_count for hint in hints]

    with transaction() as session:
        counts = retrieve_counts(session)

    def narrow_access(_):
        with transaction() as session:
            for hint in hints:
                row = session.get(MemoryEntry, hint["id"])
                scope = "task" if row.access == "task" else "workspace" if row.namespace == "workspace" else "site"
                if scope == source:
                    row.access, row.agent_id = "private", "different-agent"
        return httpx.Response(422)

    calls = responses(monkeypatch, narrow_access)
    assert (await runner.ask_model("decide", payload, Reply)).status == "ok"
    before, after = calls
    assert packed(before)["historical_hints"] == hints
    assert not packed(after).get("historical_hints")
    with transaction() as session:
        assert retrieve_counts(session) == counts


async def test_runner_provider_wait_cannot_replay_deleted_history(client, target, providers, monkeypatch):
    runner, payload = worker(client, target)
    calls = responses(monkeypatch)
    request = runner.model.request
    waits = []

    async def busy(*args, **kwargs):
        if not waits:
            raise ModelProvidersUnavailable([{"provider": "test", "reason": "busy"}], retry_after=0)
        return await request(*args, **kwargs)

    async def waiting(kind, *args, **kwargs):
        assert kind == "model_waiting"
        waits.append(kind)
        erase(runner)

    monkeypatch.setattr(runner.model, "request", busy)
    monkeypatch.setattr(runner, "provider_notice", waiting)
    assert (await runner.ask_model("decide", payload, Reply)).status == "ok"
    assert waits == ["model_waiting"] and len(calls) == 1
    assert HISTORY not in json.dumps(calls)
    assert shared(providers) == (1, 15)
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert (task.model_calls, task.prompt_tokens, task.completion_tokens) == (1, 10, 5)


@pytest.mark.parametrize("fault", ["handoff", "transport", "mutable", "malformed", "stable"])
async def test_dispatch_after_failure_checks_the_actual_wire_prompt(client, target, providers, monkeypatch, fault):
    if fault != "handoff":
        monkeypatch.setattr(providers, "ai_provider_order", "")
        monkeypatch.setattr(providers, "ai_retries", 1)
        monkeypatch.setattr("app.agent.model.retry_delay", lambda *_: 0)
    runner, payload = worker(client, target)

    def failure(request):
        if fault != "stable":
            erase(runner)
        if fault == "mutable":
            # The original caller no longer holds a hint reference, but
            # the transport already cached the original projection.
            payload.pop("historical_hints")
        if fault in {"handoff", "stable"}:
            return httpx.Response(503)
        if fault == "malformed":
            return success("{}")
        raise httpx.ConnectError("Synthetic interruption", request=request)

    calls = responses(monkeypatch, failure)
    assert (await runner.ask_model("decide", payload, Reply)).status == "ok"
    before, after = calls
    assert (before["model"] != after["model"]) is (fault == "handoff")
    assert HISTORY in json.dumps(before)
    assert (HISTORY in json.dumps(after)) is (fault == "stable")
    first, second = packed(before), packed(after)
    first.pop("historical_hints")
    second.pop("historical_hints", None)
    assert first == second
    if fault == "malformed":
        assert "Validation errors" in after["messages"][0]["content"]
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert task.model_calls == 2
        assert HISTORY not in json.dumps(task.memory)
        for sent, row in zip(calls, task.memory["model_requests"], strict=True):
            assert row["request_chars"] == len(json.dumps(sent, ensure_ascii=False, separators=(",", ":")))
            assert row["estimated_input_tokens"] == request_estimate(sent)
        expected = (10, 5) if fault == "malformed" else (request_estimate(before), before["max_tokens"])
        assert (task.prompt_tokens, task.completion_tokens) == (expected[0] + 10, expected[1] + 5)


@pytest.mark.parametrize("wire", ["native", "visual", "schema", "truncated"])
async def test_revocation_preserves_wire_contract_and_bounded_reservation(
        client, target, providers, monkeypatch, tmp_path, wire):
    if wire == "native":
        monkeypatch.setattr(providers, "ai_provider_order", "")
        monkeypatch.setattr(providers, "ai_provider", "local")
        monkeypatch.setattr(providers, "ai_base_url", "http://127.0.0.1/v1")
    elif wire == "visual":
        monkeypatch.setattr(providers, "ai_vision_models", "groq:primary")
        monkeypatch.setattr(providers, "artifact_dir", tmp_path)
        Image.new("RGB", (12, 8), "green").save(tmp_path / "screen.png")
    elif wire == "schema":
        monkeypatch.setattr(providers, "ai_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(providers, "ai_provider_rpm", 1)
    runner, payload = worker(client, target)
    erase(runner)
    if wire == "truncated":
        payload["current_page"]["text"] = "road signs " * 900
        runner.model.request_text_limits[(0, providers.ai_model, "decide")] = 2200
    observation = {"screenshot_path": "screen.png"} if wire == "visual" else None

    def reply(_):
        if wire == "native":
            return httpx.Response(200, json={"message": {"content": '{"status":"ok"}'}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"status":"ok"}'}}]})

    calls = responses(monkeypatch, reply)
    assert (await runner.ask_model("decide", payload, Reply, observation)).status == "ok"
    sent, = calls
    assert HISTORY not in json.dumps(sent) and packed(sent)["objective"] == GOAL
    if wire == "native":
        assert "format" in sent and len(sent["messages"]) == 3
    elif wire == "visual":
        assert sent["messages"][1]["content"][1]["type"] == "image_url"
    elif wire == "schema":
        assert sent["response_format"]["type"] == "json_schema" and "schema" not in packed(sent)
    elif wire == "truncated":
        assert len(sent["messages"][1]["content"]) <= 2200
    prompt = request_estimate(sent, compact_tokenizer=wire in {"native", "schema"})
    output = sent["options"]["num_predict"] if wire == "native" else sent.get("max_tokens", sent.get("max_completion_tokens"))
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        assert (task.model_calls, task.prompt_tokens, task.completion_tokens) == (1, prompt, output)
        assert task.memory["model_requests"][0]["estimated_input_tokens"] == prompt
    if wire != "native":
        assert shared(providers) == (1, prompt + output)


@pytest.mark.parametrize("change", ["expired", "revised", "tampered", "task", "workspace", "operator",
                                    "rollout", "site", "legacy_site", "legacy_deleted", "legacy_stable"])
async def test_restored_hint_needs_current_authority(client, target, providers, monkeypatch, change):
    legacy = change.startswith("legacy")
    monkeypatch.setattr(providers, "memory_enabled", not legacy)
    runner, payload = worker(client, target, legacy=legacy)
    item = runner.hints[0]
    with transaction() as session:
        if change == "expired":
            session.get(MemoryEntry, item["id"]).valid_until = time.time() - 1
        elif change == "revised":
            session.get(MemoryEntry, item["id"]).revision += 1
        elif change == "tampered":
            item["content"] += " Unsourced restored assertion."
        elif change == "task":
            session.get(AgentTask, runner.id).options = {"memory_enabled": 1}
        elif change == "workspace":
            service.policy(session, OWNER, lock=True).enabled = False
        elif change == "operator":
            monkeypatch.setattr(providers, "agent_memory_enabled", False)
        elif change == "rollout":
            monkeypatch.setattr(providers, "memory_enabled", False)
        elif change in {"site", "legacy_site"}:
            session.get(Website, target["id"]).owner = "other-workspace"
        elif change == "legacy_deleted":
            session.delete(session.get(AgentMemory, item["id"]))
    calls = responses(monkeypatch)
    if change in {"site", "legacy_site"}:
        with pytest.raises(InterruptedError):
            await runner.ask_model("decide", payload, Reply)
        assert not calls and shared(providers) == shared(providers, True) == (0, 0)
        return
    assert (await runner.ask_model("decide", payload, Reply)).status == "ok"
    assert len(calls) == 1
    assert (HISTORY in json.dumps(calls)) is (change == "legacy_stable")
    assert "Unsourced" not in json.dumps(calls)
    assert shared(providers) == (1, 15)


@pytest.mark.parametrize("ledger", ["standalone", "worker", "custom"])
async def test_research_rechecks_workspace_history_on_peer_admission(client, providers, monkeypatch, ledger):
    monkeypatch.setattr(providers, "research_enabled", True)
    result = client.post("/api/research/v1/query", json={"question": GOAL, "mode": "direct"})
    assert result.status_code == 202
    runner = ResearchRunner(*claim())
    deltas = []

    async def custom(**counters):
        deltas.append(counters)

    charge = {"standalone": None, "worker": runner.charge, "custom": custom}[ledger]
    research = Research(runner.owner, runner.question, runner.mode, runner.intent, runner.budget,
                        time.monotonic() + 30, [], runner.publish, runner.gate,
                        charge=charge)
    with transaction() as session:
        item = add(session, HISTORY)
    hints = integration.filter_current(OWNER, [{"id": item.id, "revision": item.revision}])
    assert HISTORY in json.dumps(hints)

    def erase_first(_):
        with transaction() as session:
            service.forget(session, service.Scope(OWNER), [item.id])
        return httpx.Response(422)

    calls = responses(monkeypatch, erase_first)
    data = {"question": GOAL, "long_term_hints_untrusted": hints}
    assert (await research.ask("synthesize", "Return a status.", Reply, data)).status == "ok"
    before, after = calls
    assert (HISTORY in json.dumps(before)) is (ledger != "custom")
    assert HISTORY not in json.dumps(after)
    assert research.metrics["model_calls"] == 2 and research.token_count == 15
    assert shared(providers) == (1, 0) and shared(providers, True) == (1, 15)
    if ledger == "worker":
        with transaction() as session:
            assert session.get(ResearchTask, runner.id).usage == {"model_calls": 2, "tokens_charged": 15}
    elif ledger == "custom":
        assert all(row.keys() <= {"model_calls", "tokens_charged"} for row in deltas)
        assert sum(row.get("tokens_charged", 0) for row in deltas) == 15
        assert sum(row.get("model_calls", 0) for row in deltas) == 2


async def test_deletion_while_admission_paused_rechecks_same_peer_without_extra_calls(
        client, target, providers, monkeypatch):
    runner, payload = worker(client, target)
    waits = []

    def pause(_):
        with transaction() as session:
            session.get(Job, runner.id).pause_requested = True
        runner.gate.clear()
        return httpx.Response(422)

    async def resume_after_deletion():
        if not runner.gate.is_set():
            assert shared(providers, True) == (0, 0)
            erase(runner)
            with transaction() as session:
                session.get(Job, runner.id).pause_requested = False
            waits.append("resumed")
            runner.gate.set()

    monkeypatch.setattr(runner.gate, "wait", resume_after_deletion)
    calls = responses(monkeypatch, pause)
    assert (await runner.ask_model("decide", payload, Reply)).status == "ok"
    assert waits == ["resumed"]
    before, after = calls
    assert HISTORY in json.dumps(before) and HISTORY not in json.dumps(after)
    assert shared(providers) == (1, 0) and shared(providers, True) == (1, 15)
    with transaction() as session:
        assert session.get(AgentTask, runner.id).model_calls == 2


@pytest.mark.parametrize("change", ["cancel", "lease", "owner"])
async def test_revocation_never_overrides_worker_controls(client, target, providers, monkeypatch, change):
    runner, payload = worker(client, target)
    calls = responses(monkeypatch)
    erase(runner)
    with transaction() as session:
        job = session.get(Job, runner.id)
        if change == "cancel":
            job.cancel_requested = True
        elif change == "owner":
            job.owner = "other-workspace"
        else:
            job.lease_token = "other-worker"
    with pytest.raises(asyncio.CancelledError if change == "cancel" else InterruptedError):
        await runner.ask_model("decide", payload, Reply)
    assert not calls and shared(providers) == shared(providers, True) == (0, 0)


@pytest.mark.parametrize("scope", ["agent", "compacted", "site", "research", "conversation"])
@pytest.mark.parametrize("during_retry", [False, True])
async def test_history_free_requests_still_require_the_original_worker_scope(
        client, target, providers, monkeypatch, scope, during_retry):
    if scope in {"research", "conversation"}:
        monkeypatch.setattr(providers, "research_enabled", True)
        assert client.post("/api/research/v1/query", json={"question": GOAL, "mode": "direct"}).status_code == 202
        runner = ResearchRunner(*claim())
        research = Research(runner.owner, runner.question, runner.mode, runner.intent, runner.budget,
                            time.monotonic() + 30, [], runner.publish, runner.gate, charge=runner.charge)

        async def ask():
            await research.ask("synthesize", "Return a status.", Reply, {"question": GOAL})
    else:
        runner, payload = worker(client, target)
        if scope == "compacted":
            payload["current_page"]["text"] = "road signs " * 900
            for index, model in enumerate(("primary", "router")):
                runner.model.request_text_limits[(index, model, "decide")] = 2200
        else:
            payload["historical_hints"] = []

        async def ask():
            await runner.ask_model("decide", payload, Reply)

    def change_owner(_=None):
        with transaction() as session:
            if scope == "site":
                session.get(Website, target["id"]).owner = "another-tenant"
            elif scope == "conversation":
                session.get(ResearchConversation, runner.conversation).owner = "another-tenant"
            else:
                session.get(Job, runner.id).owner = "another-tenant"
        return httpx.Response(422)

    calls = responses(monkeypatch, change_owner)
    if not during_retry:
        change_owner()
    with pytest.raises(InterruptedError):
        await ask()
    issued = int(during_retry)
    assert HISTORY not in json.dumps(calls) and len(calls) == issued
    assert shared(providers) == (issued, 0) and shared(providers, True) == (0, 0)
    with transaction() as session:
        if scope in {"research", "conversation"}:
            usage = session.get(ResearchTask, runner.id).usage
            assert usage.get("model_calls", 0) == research.metrics["model_calls"] == issued
            assert usage.get("tokens_charged", 0) == research.token_count == 0
        else:
            task = session.get(AgentTask, runner.id)
            assert (task.model_calls, task.prompt_tokens, task.completion_tokens) == (issued, 0, 0)
