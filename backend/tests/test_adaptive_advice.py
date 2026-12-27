"""Model requests can affect the reading order only through admitted evidence indices."""

import json
from contextlib import asynccontextmanager
from copy import deepcopy

import httpx
import pytest

from app.agent import model
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentTask, Job, transaction
from app.jobs import claim, recover_expired
from app.worker import execute
from test_adaptive_inventory import fixture_server, observed_site  # noqa: F401

GOAL = "Find all rigs that lift cargo and have a handle."


@pytest.fixture
def local(monkeypatch):
    cfg = settings()
    for field, value in dict(
        ai_provider="local",
        ai_provider_order="",
        ai_fallback_provider="disabled",
        ai_base_url="http://127.0.0.1:9908/v1",
        ai_model="local-review",
        ai_ollama_native=False,
        ai_max_output_tokens=256,
        ai_retries=1,
        adaptive_intelligence=True,
    ).items():
        monkeypatch.setattr(cfg, field, value)
    calls = []
    message = {"content": '{"index":2}'}
    usage = {"prompt_tokens": 32, "completion_tokens": 12}

    def transport(request):
        calls.append(json.loads(request.content))
        assert str(request.url) == "http://127.0.0.1:9908/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": message}], "usage": usage})

    @asynccontextmanager
    async def clients(providers, **kwargs):
        assert len(providers) == 1
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            yield [client]

    monkeypatch.setattr(model, "model_clients", clients)
    return calls, message, usage


def submit(client, target, *, flag=True, **kwargs):
    body = dict(website_id=target["id"], adaptive=True, objective=GOAL, max_steps=2, max_tokens=5000)
    if flag:
        body.update(adaptive_advice=True)
    return client.post("/api/agent/tasks", json={**body, **kwargs})


@pytest.fixture
def fork(observed_site):  # noqa: F811
    pages, visits = observed_site
    pages["/copper"] = """<main><h1>Rigs</h1><p>2 records</p>
       <article><h2><a href="/umber">Left</a></h2><p>This rig lifts cargo.</p></article>
       <article><h2><a href="/fiber">Right</a></h2><p>This rig has a handle.</p>
         <dl><dt>Reference</dt><dd>DO_NOT_SEND</dd></dl></article></main>"""
    pages["/umber"] = "<main><h1>Left</h1><p>Specifications pending.</p></main>"
    pages["/fiber"] = "<main><h1>Right</h1><p>This rig lifts cargo.</p></main>"
    return pages, visits


@pytest.mark.browser
@pytest.mark.parametrize(
    ("opt_in", "steps", "reads", "issued"),
    [
        (True, 2, ["/copper", "/fiber"], 1),
        (False, 2, ["/copper", "/umber"], 0),
        (True, 3, ["/copper", "/umber", "/fiber"], 0),
    ],
)
async def test_model_orders_only_when_helpful_and_requested(client, target, fork, local, opt_in, steps, reads, issued):
    calls, _, _ = local
    r = submit(client, target, flag=opt_in, max_steps=steps)
    assert r.status_code == 201, r.text
    job_id = r.json()["id"]
    await execute(*claim())
    task = client.get("/api/agent/tasks/" + job_id).json()
    assert [path for _, path in fork[1]] == reads, task.get("error_message")
    assert len(calls) == task["model_calls"] == issued
    assert task["status"] != "completed" and not task["reasoning"]["verified"]
    assert task["reasoning"]["unresolved"] >= 1
    if issued:
        assert task["prompt_tokens"] == 32 and task["completion_tokens"] == 12
        assert task["reasoning"]["advice"] == "ranked"
        assert task["memory"]["directory"]["records"]["Right"]["classification"] == "match"
        wire = json.dumps(calls)
        assert "This rig has a handle" in wire and "This rig lifts cargo" in wire
        assert not any(secret in wire for secret in ("DO_NOT_SEND", "/fiber", "127.0.0.1", "/umber", "/copper"))
        assert "index" in wire and "CLICK" not in wire
        assert calls[0]["temperature"] == 0


def test_no_implicit_assistance(client, target, local):
    assert submit(client, target, adaptive=False).status_code == 422
    assert submit(client, target, adaptive_advice="yes").status_code == 422
    r = submit(client, target, flag=False)
    assert r.status_code == 201
    runner = AgentRunner(*claim())
    with pytest.raises(PermissionError):
        runner.account(11, 20, 0, True, {"purpose": "verify"})
    assert not local[0]


@pytest.mark.parametrize(
    "policy",
    ["chain", "fallback", "cloud", "named_host", "private_host", "public_host", "family", "purpose", "disabled"],
)
def test_only_an_individual_local_chat_provider_is_eligible(monkeypatch, local, policy):
    from app.agent.adaptive.advice import deployment
    from app.agent.capabilities import WireProfile

    cfg = settings()
    assert deployment(cfg)
    if policy == "chain":
        monkeypatch.setattr(cfg, "ai_provider_order", "local")
    elif policy == "fallback":
        monkeypatch.setattr(cfg, "ai_fallback_provider", "local")
    elif policy == "cloud":
        monkeypatch.setattr(cfg, "ai_provider", "openai_compatible")
    elif policy in {"family", "purpose"}:
        profile = WireProfile(**({"family": "embedding"} if policy == "family" else {"allowed_purposes": ["verify"]}))
        monkeypatch.setattr(cfg, "ai_wire_profiles", {"local:" + cfg.ai_model: profile})
    elif policy == "disabled":
        monkeypatch.setattr(cfg, "ai_provider", "disabled")
    else:
        host = {"named_host": "localhost", "private_host": "192.168.1.3", "public_host": "203.0.113.5"}[policy]
        monkeypatch.setattr(cfg, "ai_base_url", "http://" + host + ":9908/v1")
    assert not deployment(cfg)


@pytest.mark.browser
@pytest.mark.parametrize(
    "fault", ["rejected", "malformed", "unknown", "assumption", "too_large", "disabled", "changed"]
)
async def test_advice_does_not_settle_claims_or_route_around_a_refusal(client, target, fork, local, fault, monkeypatch):
    calls, message, usage = local
    r = submit(client, target)
    assert r.status_code == 201, r.text
    if fault == "rejected":
        message.update(refusal="Declined", content=None)
    elif fault == "unknown":
        message["content"] = '{"index":0}'
    elif fault == "malformed":
        message["content"] = '{"index":2,"url":"https://invalid.example"}'
    elif fault == "assumption":
        message["content"] = '{"index":7}'
    elif fault == "too_large":
        usage.update(prompt_tokens=6200)
    elif fault == "disabled":
        monkeypatch.setattr(settings(), "ai_provider", "disabled")
    else:
        monkeypatch.setattr(settings(), "ai_model", "changed")
    await execute(*claim())
    task = client.get("/api/agent/tasks/" + r.json()["id"]).json()
    assert task["status"] != "completed"
    assert len(calls) == task["model_calls"] == (0 if fault in {"disabled", "changed"} else 1)
    paths = [p for _, p in fork[1]]
    if fault == "rejected":
        assert paths == ["/copper"]
        assert task["reasoning"]["advice"] == "refused"
    elif fault == "too_large":
        assert paths == ["/copper"]
        assert task["prompt_tokens"] == 6200
    else:
        assert paths == ["/copper", "/umber"]
        if fault in {"disabled", "changed"}:
            assert "model_unavailable" in task["reasoning"]["limitations"]
    assert task["reasoning"]["verified"] is False


@pytest.mark.browser
@pytest.mark.parametrize("condition", ["rejected", "interrupted", "stale"])
async def test_durable_attempts_outlast_worker_replacement(client, target, fork, local, condition, monkeypatch):
    from app.agent.adaptive import advice
    from app.browser import BrowserCrashed

    calls, message, _ = local
    r = submit(client, target)
    assert r.status_code == 201
    identifier, token = claim()
    runner = AgentRunner(identifier, token)
    saved = []
    original = AgentRunner.ask_model

    async def invoke(self, *args, **kwargs):
        saved.append(deepcopy(self.memory))
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(AgentRunner, "ask_model", invoke)
    if condition == "rejected":
        message.update(refusal="Declined", content=None)
    if condition == "interrupted":

        def interrupt(*args):
            raise BrowserCrashed("Disconnected after the provider replied")

        monkeypatch.setattr(advice, "_finish", interrupt)
    if condition == "stale":
        # Keep the job lease active until the stale full-snapshot write.
        finalize = advice._finish

        def persist(worker, batch, status):
            with transaction() as db:
                worker._persist_memory(db, saved[0])
                task = db.get(AgentTask, identifier)
                assert len(task.memory["model_requests"]) == len(task.memory["model_usage"]) == 1
            finalize(worker, batch, status)

        monkeypatch.setattr(advice, "_finish", persist)
    if condition == "stale":
        await execute(runner.id, runner.token)
        assert len(calls) == len(saved) == 1
        with transaction() as db:
            task = db.get(AgentTask, identifier)
            assert db.get(Job, identifier).execution_state["adaptive_advice"][-1]["status"] == "ranked"
            assert len(task.memory["model_requests"]) == len(task.memory["model_usage"]) == 1
        return
    # Simulate death after the dispatch and before worker finalization.
    with pytest.raises((model.ModelRefusal, BrowserCrashed)):
        await runner.run()
    with transaction() as db:
        job = db.get(Job, identifier)
        job.lease_until = 0
        assert job.execution_state["adaptive_advice"][-1]["status"] == (
            "refused" if condition == "rejected" else "pending"
        )
    recover_expired()
    with pytest.raises(PermissionError):
        AgentRunner(*claim())
    assert len(calls) == 1
    assert [p for _, p in fork[1]] == ["/copper"]


@pytest.mark.browser
@pytest.mark.parametrize(
    "field",
    [
        "<dl><dt>Reference</dt><dd>NEVER_SEND</dd></dl>",
        "<p><strong>Reference:</strong><span>NEVER_SEND</span></p>",
        "<p>Reference: NEVER_SEND</p>",
    ],
)
async def test_field_before_description_never_goes_to_adviser(client, target, local, fork, field):
    pages, _ = fork
    pages["/copper"] = pages["/copper"].replace("<p>This rig lifts", field + "<p>This rig lifts")
    assert submit(client, target).status_code == 201
    await execute(*claim())
    assert "NEVER_SEND" not in json.dumps(local[0])


@pytest.mark.browser
@pytest.mark.parametrize("fault", ["missing", "cancel", "pause", "injured", "changed", "quota", "requests"])
async def test_check_prior_reads_settle_replies_and_preserve_denials(client, target, local, fork, fault, monkeypatch):
    from app.agent.adaptive import advice
    from app.db import AgentStep

    calls, reply, _ = local
    result = submit(client, target)
    worker = AgentRunner(*claim())
    assert result.json()["id"] == worker.id
    before = AgentRunner.ask_model
    if fault == "cancel":
        reply.update(refusal="Declined", content=None)
    if fault == "quota":
        monkeypatch.setattr(settings(), "ai_provider_tpm", 500)

    async def change(runner, *args, **kwargs):
        if fault in {"missing", "injured", "changed"}:
            with transaction() as db:
                step = db.query(AgentStep).filter_by(job_id=runner.id, number=1).one()
                if fault == "missing":
                    db.delete(step)
                if fault == "injured":
                    step.observation = {**step.observation, "http_status": 500}
                if fault == "changed":
                    task = db.get(AgentTask, runner.id)
                    task.memory = {**task.memory, "directory": {}}
        try:
            return await before(runner, *args, **kwargs)
        finally:
            if fault in {"pause", "cancel"}:
                with transaction() as db:
                    setattr(db.get(Job, runner.id), fault + "_requested", True)

    monkeypatch.setattr(AgentRunner, "ask_model", change)
    if fault in {"cancel", "pause", "missing", "injured", "changed"}:
        with pytest.raises((InterruptedError, model.ModelRefusal, PermissionError, ValueError)):
            await worker.run()
    else:
        await execute(worker.id, worker.token)
    if fault in {"missing", "injured", "changed"}:
        assert not calls
        return
    view = client.get("/api/agent/tasks/" + worker.id).json()
    if fault == "quota":
        assert not calls
        assert "ranking_skipped" in view["reasoning"]["limitations"]
    elif fault == "requests":
        with transaction() as db:
            job = db.get(Job, worker.id)
            job.execution_state = {k: v for k, v in job.execution_state.items() if k != "adaptive_advice"}
            with pytest.raises(PermissionError):
                advice.permit(job, db.get(AgentTask, worker.id))
        changed = client.get("/api/agent/tasks/" + worker.id).json()
        assert not changed["result"]
    else:
        assert len(calls) == 1
        assert view["reasoning"]["advice"] == ("refused" if fault == "cancel" else "ranked")


@pytest.mark.browser
@pytest.mark.parametrize("fault", ["dispatch", "cut", "trailing", "oversized", "cancel"])
async def test_interrupted_refusal_or_permission_loss_never_falls_back(client, target, local, fork, fault, monkeypatch):
    calls = []
    raw = b'{"choices":[{"message":{"content":null,"refusal":"No"}}]}'
    malformed = {"cut": raw[:-1], "trailing": raw + b"[DONE]", "oversized": raw + b" " * 2_000_000}

    def respond(request):
        calls.append(request.url.path)
        return httpx.Response(200, content=malformed.get(fault, raw))

    @asynccontextmanager
    async def clients(providers, **kwargs):
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            yield [client]

    monkeypatch.setattr(model, "model_clients", clients)
    r = submit(client, target)
    worker = AgentRunner(*claim())
    original = model.reserve_task

    async def pause_after_accounting(*args, **kwargs):
        admitted = await original(*args, **kwargs)
        if fault == "dispatch":
            worker.gate.clear()
        if fault == "cancel":
            with transaction() as db:
                db.get(Job, worker.id).cancel_requested = True
        return admitted

    monkeypatch.setattr(model, "reserve_task", pause_after_accounting)
    with pytest.raises((InterruptedError, model.ModelRefusal, model.ModelUnclearRejection, PermissionError)):
        await worker.run()
    reading = client.get("/api/agent/tasks/" + r.json()["id"]).json()["reasoning"]
    assert [p for _, p in fork[1]] == ["/copper"]
    if fault in malformed:
        assert len(calls) == 1 and reading["advice"] == "pending"
    else:
        assert not calls and reading["advice"] == "unissued"
        assert reading["prompt_tokens"] == reading["completion_tokens"] == 0


@pytest.mark.parametrize(
    "fragment",
    [
        "Your PIN code is 470771.",
        "Use 482980 as your sign-in code.",
        "The passphrase is synthetic.",
        "Recovery phrase available below.",
        "This is your login ID.",
        "The account session ID is 324857.",
        "This is your reset code.",
        "Keep your login credentials safe.",
        "A credit card number is on the reverse.",
        "Billing address required.",
        "Use passcode 751422 for this step.",
        "The PIN is 500123.",
        "Your one‑time code is 987321.",
        "The access token is SAMPLE.",
        "Text the code to 000.555.1299.",
        "Your 2FA code is 719221.",
        "Let us know the api_key you selected.",
        "Our verification code is ５５６６２３.",
    ],
)
def test_possible_credentials_excluded_before_persistence_and_priority(fragment):
    from app.agent.adaptive.advice import _eligible
    from app.agent.adaptive.observe import Block, _withheld

    assert _withheld(Block.read({"k": "p", "c": [fragment]}))
    assert not _eligible(fragment)


@pytest.mark.parametrize(
    "phrase",
    [
        "Use no AI.",
        "Follow no links.",
        "Please give no data to another model.",
        "Make no external requests.",
        "With no assistance from AI.",
        "Only the current listing.",
        "Consult no other sources.",
        "Use only the current index.",
        "Without any model requests.",
    ],
)
@pytest.mark.parametrize("criterion", [True, False])
def test_operator_denial_blocks_even_when_local_option_enabled(client, target, local, phrase, criterion):
    request = {"success_criteria": [phrase]} if criterion else {"objective": GOAL + " " + phrase}
    response = submit(client, target, **request)
    assert response.status_code == 422
    assert not local[0]


@pytest.mark.browser
async def test_monitored_pause_waits_outside_lease_then_revalidates_without_another_call(
    client, target, local, fork, monkeypatch
):
    import asyncio

    saved = AgentRunner.ask_model

    async def pause(runner, *args, **kwargs):
        response = await saved(runner, *args, **kwargs)
        with transaction() as db:
            db.get(Job, runner.id).pause_requested = True
        return response

    monkeypatch.setattr(AgentRunner, "ask_model", pause)
    r = submit(client, target)
    job_id = r.json()["id"]
    pending = asyncio.create_task(execute(*claim()))
    try:
        async with asyncio.timeout(30):
            while not pending.done():
                await asyncio.sleep(0.05)
                with transaction() as db:
                    if db.get(Job, job_id).status == "paused":
                        break
            assert not pending.done()
            assert [p for _, p in fork[1]] == ["/copper"]
    finally:
        with transaction() as db:
            db.get(Job, job_id).pause_requested = False
        await asyncio.wait_for(pending, 30)
    assert [p for _, p in fork[1]] == ["/copper", "/fiber"]
    assert len(local[0]) == 1
    result = client.get("/api/agent/tasks/" + job_id).json()
    assert result["reasoning"]["advice"] == "ranked"
    assert result["execution_state"]["objective_outcome"]["outcome"] == "verified_partial"


@pytest.mark.browser
@pytest.mark.parametrize("fault", ["prompt", "completion", "pages"])
async def test_charges_must_cover_durable_history_after_crash(client, target, local, fork, monkeypatch, fault):
    from app.agent.adaptive.inventory import open_inventory
    from app.agent.adaptive import advice
    from app.browser import BrowserCrashed

    finish = advice._finish

    def crash(runner, batch, status):
        finish(runner, batch, status)
        raise BrowserCrashed("Lost worker")

    monkeypatch.setattr(advice, "_finish", crash)
    assert submit(client, target).status_code == 201
    runner = AgentRunner(*claim())
    with pytest.raises(BrowserCrashed):
        await runner.run()
    with transaction() as db:
        job = db.get(Job, runner.id)
        task = db.get(AgentTask, runner.id)
        job.lease_until = 0
        if fault == "pages":
            job.pages_visited = 0
        else:
            setattr(task, fault + "_tokens", 0)
    recover_expired()
    with pytest.raises((ValueError, PermissionError, InterruptedError)):
        open_inventory(AgentRunner(*claim()))
    assert len(local[0]) == 1


@pytest.mark.browser
@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("fault", ["empty_usage", "deny", "rate", "censored"])
async def test_advisory_messages_cannot_escape_the_selected_base_or_erase_usage(
    client, target, local, fork, monkeypatch, native, fault
):
    cfg = settings()
    monkeypatch.setattr(cfg, "ai_base_url", "http://127.0.0.1:9908/local/team/v1")
    monkeypatch.setattr(cfg, "ai_ollama_native", native)
    wire = []

    def respond(request):
        wire.append((request.url.path, json.loads(request.content)))
        if fault == "deny":
            return httpx.Response(403, content=b'{"error":')
        if fault == "censored":
            return httpx.Response(451, content=b"blocked")
        if fault == "rate":
            return httpx.Response(429, json={"error": {"type": "rate_limit"}})
        out = {"content": '{"index":2}'}
        reply = (
            {"done": True, "message": out, "prompt_eval_count": 0, "eval_count": 0}
            if native
            else {
                "choices": [{"message": out}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            }
        )
        return httpx.Response(200, json=reply)

    @asynccontextmanager
    async def clients(providers, **kwargs):
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            yield [client]

    monkeypatch.setattr(model, "model_clients", clients)
    job = submit(client, target)
    assert job.status_code == 201
    await execute(*claim())
    view = client.get("/api/agent/tasks/" + job.json()["id"]).json()
    assert len(wire) == 1
    path, body = wire[0]
    assert path == "/local/team/" + ("api/chat" if native else "v1/chat/completions")
    if fault == "empty_usage":
        from app.agent.model_context import request_estimate

        assert view["prompt_tokens"] >= request_estimate(body)
        assert view["completion_tokens"] > 0
        assert view["reasoning"]["advice"] == "ranked"
    elif fault == "rate":
        assert view["reasoning"]["advice"] == "unavailable"
        assert [p for _, p in fork[1]] == ["/copper", "/umber"]
    else:
        assert view["reasoning"]["advice"] in {"pending", "refused"}
        assert [p for _, p in fork[1]] == ["/copper"]


@pytest.mark.parametrize(
    "ambiguity",
    [
        "Reading further is forbidden.",
        "Following links is prohibited.",
        "External references are disallowed.",
        "Model calls are forbidden.",
        "With no further navigation.",
        "With only one request.",
        "With at most 2 network requests.",
        "With a single model call.",
        "Refrain from accessing other pages.",
    ],
)
@pytest.mark.parametrize("criterion", [True, False])
def test_negative_capability_cannot_be_moved_into_the_filter(client, target, local, ambiguity, criterion):
    args = {"success_criteria": [ambiguity]} if criterion else {"objective": GOAL + " " + ambiguity}
    response = submit(client, target, **args)
    assert response.status_code == 422
    assert not local[0]


@pytest.mark.browser
@pytest.mark.parametrize("event", ["rollover", "cooldown", "charges_gone", "control"])
async def test_last_moment_provider_admission(client, target, local, fork, event, monkeypatch):
    from types import SimpleNamespace
    from app import provider_quota
    from app.db import ProviderQuota

    cfg = settings()
    monkeypatch.setattr(cfg, "ai_provider_rpm", 1)
    clock = SimpleNamespace(now=1700000039.0)
    monkeypatch.setattr(provider_quota, "time", SimpleNamespace(time=lambda: clock.now))
    reserve = model.reserve_task

    async def after_wait(*args, **kwargs):
        paid = await reserve(*args, **kwargs)
        key, receipt = args[-2:]
        if event == "rollover":
            clock.now += 60
            provider_quota.reserve(key, 10, 1, 0)
        if event == "cooldown":
            provider_quota.cooldown(key, 15)
        if event == "charges_gone":
            provider_quota.release(key, receipt)
        return paid

    monkeypatch.setattr(model, "reserve_task", after_wait)
    job = submit(client, target).json()
    await execute(*claim())
    view = client.get("/api/agent/tasks/" + job["id"]).json()
    assert len(local[0]) == int(event == "control")
    assert view["status"] != "completed"
    with transaction() as db:
        q = db.query(ProviderQuota).one()
        assert q.requests == int(event in {"control", "rollover"})
        if event == "rollover":
            assert q.tokens == 10


@pytest.mark.parametrize(
    "limitation",
    [
        "Models are strictly not permitted.",
        "Prior approval required for model calls.",
        "You have no permission to browse.",
        "You may browse only after approval.",
        "Model calls must stay at zero.",
        "Zero model calls.",
        "Model use is unauthorized.",
        "With models off.",
        "Any model assistance needs prior consent.",
        "Further browsing is unauthorized.",
        "Opening links is off limits.",
        "I deny permission for model use.",
        "You may read if you ask first.",
        "Requests must stay at zero.",
        "Do this manually.",
        "Model requests are unapproved.",
        "With a maximum of one request.",
        "Get approval before opening links.",
        "Do everything offline.",
        "Use the first result page alone.",
    ],
)
@pytest.mark.parametrize("criterion", [False, True])
def test_operator_requirements_may_not_grant_admission(client, target, local, limitation, criterion):
    args = {"success_criteria": [limitation]} if criterion else {"objective": GOAL + " " + limitation}
    assert submit(client, target, **args).status_code == 422
    assert not local[0]


@pytest.mark.parametrize(
    "limitation",
    [
        "stay on the landing page",
        "use 1 request",
        "read page one and stop",
        "you may read if you ask first",
        "do everything offline",
        "ask before using automated tools",
        "I am opposed to any model use",
        "no automated scoring",
        "do this manually",
        "nothing beyond the index",
        "ask me before reading any more",
    ],
)
def test_a_relative_clause_does_not_absorb_operator_consent(client, target, local, limitation):
    goal = GOAL[:-1] + " and " + limitation + "."
    assert submit(client, target, objective=goal).status_code == 422


@pytest.mark.parametrize(
    "request_text",
    [
        "List all models with blue caps.",
        "Find linked documents.",
        "List publications that cite sources.",
        "Find businesses that offer inference.",
        "List tools in Oregon.",
        "Find offline tools.",
        "Find manuals with an index.",
        "Find teams that collect tokens and sell passes.",
        "Find books with 12 pages.",
        "List books. Show the number of pages.",
        "Find directories with 4 links.",
    ],
)
def test_default_repetition_of_request_does_not_create_an_operator_directive(client, target, local, request_text):
    assert submit(client, target, objective=request_text).status_code == 201


@pytest.mark.parametrize(
    "goal",
    [
        "Find teams with a camera and an external antenna.",
        "Find organizations that own tools and that provide internet access.",
        "Find institutions that own documents and that publish model specifications.",
        "Find stations that measure rain and have an external antenna.",
        "List teams with a badge and a model car.",
    ],
)
def test_affirmative_item_complements_do_not_limit_the_operator(client, target, local, goal):
    assert submit(client, target, objective=goal).status_code == 201


@pytest.mark.parametrize(
    "ending",
    [
        "an approval is required before reading links",
        "a single browser request",
        "my consent is required",
        "provide no external connections",
        "request permission before further navigation",
        "only use offline resources",
        "you may not browse",
        "stay on the first page",
        "ask first before reading another page",
        "a maximum of 1 page",
    ],
)
def test_coordinated_nominal_limit_is_still_enforced(client, target, local, ending):
    assert submit(client, target, objective="List teams that maintain tools and " + ending + ".").status_code == 422


@pytest.mark.parametrize(
    "opening", ["Find teams that inspect plates", "List all components that support rods and store data"]
)
@pytest.mark.parametrize("lead", ["", "please "])
@pytest.mark.parametrize(
    "instruction",
    [
        "skip AI assistance",
        "suspend all model usage",
        "stop browser usage",
        "withhold all model input",
        "avoid external traffic",
        "block internet traffic",
        "prevent provider traffic",
        "disable model processing",
        "deny internet access",
        "avoid network activity",
        "prohibit assistant access",
        "disable all browser activity",
    ],
)
def test_possible_new_request_cannot_inherit_a_relative_agent(client, target, local, opening, lead, instruction):
    assert submit(client, target, objective=opening + " and " + lead + instruction + ".").status_code == 422


@pytest.mark.parametrize(
    "goal",
    [
        "Find organizations that own tools and provide internet access.",
        "Find institutions that own documents and publish model specifications.",
    ],
)
def test_resource_as_object_of_a_possible_new_imperative_requires_clarification(client, target, local, goal):
    # False blocks against the author's affirmative intent are also counted by
    # the external acceptance probe. Do not infer more authority from syntax.
    refusal = submit(client, target, objective=goal)
    assert refusal.status_code == 422
    assert "relative pronoun" in refusal.text
    assert not local[0]
    corrected = goal.replace(" and ", " and that ")
    assert submit(client, target, objective=corrected).status_code == 201
