"""Run the provider request and accounting path with an in-process HTTP transport.

The deterministic responder sees the serialized model request and no fixture
answers. No socket carries a provider request. "Reported" token counts are
synthetic HTTP metadata based on byte length, never a bill.
"""
from contextlib import asynccontextmanager
import hashlib
import json
import math
from pathlib import Path
import time
from unittest.mock import patch

from lifecycle import publication_audit
import probe


async def run(client, emit, baseline, *, budgets=()):
    if baseline:
        raise RuntimeError("This check requires candidate promotion")
    import httpx
    import recovery_transfer_probe as harness
    from sqlalchemy import select
    from app.agent import model
    from app.agent.contracts import Decision, ExcerptSelection, Verification
    from app.agent.controller import Controller
    from app.agent.runner import AgentRunner
    from app.db import ProviderQuota
    from app.db import AgentStep, AgentTask, Job, Session, transaction

    schemas = {"decide": Decision, "synthesize": ExcerptSelection, "verify": Verification}
    emit(dict(wire_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              protocol="in-process HTTPX transport", includes_request_formatting=True,
              reported_units="synthetic bytes divided by four", estimated_units="worker reservation"))
    async with harness.loopback() as web:
        config = harness.settings()
        for native in (False, True):
            site = harness.register(client, web)
            arm = "native" if native else "compatible"

            async def exercise(phase, record, *, steps=2, limit=12, token_limit=None):
                objective = f"What is the {record['field'].lower()} of {record['subject']}?"
                web.update(pages=harness.site_content(probe.RECIPE, record, "fresh"), loads=[])
                calls = []
                sizes = []
                reads = 0
                original = Controller.observe
                account = AgentRunner.account
                denied = []

                def metered(runner, prompt, completion, latency, reserve, reservation=None, **kwargs):
                    try:
                        return account(runner, prompt, completion, latency, reserve, reservation, **kwargs)
                    except model.ModelBudgetExceeded as exc:
                        if reserve and kwargs.get("session") is not None:
                            denied.append({"type": type(exc).__name__, "purpose": reservation["purpose"],
                                           "requested": prompt + completion, "available": exc.available_tokens})
                        raise

                def quota():
                    with Session() as session:
                        rows = session.execute(select(ProviderQuota.window, ProviderQuota.requests,
                                                      ProviderQuota.tokens)).all()
                        if len(rows) > 1:
                            raise RuntimeError("Expected only the disposable local model")
                        return rows[0] if rows else (int(time.time() // 60), 0, 0)

                async def release(controller, **kwargs):
                    nonlocal reads
                    page = await original(controller, **kwargs)
                    reads += 1
                    if reads == 1:
                        await controller.page.evaluate("""() => {
                            const template = document.querySelector('template');
                            if (template) document.querySelector('section').replaceWith(template.content.cloneNode(true));
                        }""")
                    return page

                def reply(request):
                    assert request.url.host == "127.0.0.1" and request.method == "POST"
                    assert request.url.path == ("/api/chat" if native else "/v1/chat/completions")
                    data = json.loads(request.content)
                    payload = json.loads(data["messages"][1]["content"])
                    kind = payload["purpose"]
                    sizes.append(len(request.content))
                    calls.append(kind)
                    result = harness._decide(kind, payload, schemas[kind], False)
                    content = result.model_dump_json()
                    if phase == "malformed" and kind == "verify":
                        content = '{"complete":true}'
                    ip = math.ceil(len(request.content) / 4)
                    op = math.ceil(len(content.encode()) / 4)
                    include_usage = phase != "mixed" or kind != "verify"
                    message = {"role": "assistant", "content": content}
                    if native:
                        response = {"message": message, "done": True}
                        if include_usage:
                            response.update(prompt_eval_count=ip, eval_count=op)
                    else:
                        response = {"choices": [{"message": message, "finish_reason": "stop"}]}
                        if include_usage:
                            response.update(usage=dict(prompt_tokens=ip, completion_tokens=op, total_tokens=ip + op))
                    return httpx.Response(200, json=response)

                @asynccontextmanager
                async def in_process(providers, *, provider_locality, **kwargs):
                    assert len(providers) == 1 and list(provider_locality) == [True]
                    async with httpx.AsyncClient(transport=httpx.MockTransport(reply), **kwargs) as stub:
                        yield [stub]

                start = time.perf_counter()
                identifier = harness.post(client, "/api/agent/tasks", website_id=site["id"], objective=objective,
                                          mode="autonomous", memory_enabled=True, max_steps=steps, max_tokens=token_limit,
                                          visual_reasoning=False, session_persistence=False,
                                          allow_search_input=False, allow_form_input=False, allow_downloads=False)["id"]
                lease = harness.claim()
                assert lease and lease[0] == identifier
                with transaction() as session:
                    job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
                    budget = harness.adaptive_budget(objective, harness.select_route(objective, task.options),
                                                     {**task.options, "mode": task.mode},
                                                     started_at=job.started_at, duration=60)
                    assert limit <= budget["max_model_calls"]
                    if not budgets:
                        task.memory = {**task.memory, "adaptive_budget": {**budget, "max_model_calls": limit}}
                    elif limit != budget["max_model_calls"]:
                        raise RuntimeError("Token study requires unchanged model-call limits")
                previous = quota()
                with (patch.object(Controller, "observe", release), patch.object(model, "model_clients", in_process),
                      patch.object(AgentRunner, "account", metered)):
                    await harness.execute(*lease)
                later = quota()
                with Session() as session:
                    job, task = session.get(Job, identifier), session.get(AgentTask, identifier)
                    events = session.scalars(select(AgentStep).where(
                        AgentStep.job_id == identifier).order_by(AgentStep.number)).all()
                    usage = list(task.memory.get("model_usage", {}).values())
                    measured = {key: sum(row[key] for row in usage) for key in (
                        "estimated_input", "estimated_output", "reported_input", "reported_output")}
                    balanced = (measured["estimated_input"] + measured["reported_input"] == task.prompt_tokens
                                and measured["estimated_output"] + measured["reported_output"] == task.completion_tokens)
                    quota_balanced = (None if previous[0] != later[0] else
                                      later[1] - previous[1] == task.model_calls and
                                      later[2] - previous[2] == task.prompt_tokens + task.completion_tokens)
                    emit(dict(arm=arm, phase=phase, cap=steps, allowance=limit, admissions=task.model_calls,
                              quota_balanced=quota_balanced, denied=denied, token_limit=token_limit,
                              http_payload_bytes=sizes, calls=calls, reads=reads,
                              loads=len(web["loads"]), unauthorized=sum(
                                  method != "GET" or path not in web["pages"] for method, path in web["loads"]),
                              terminal=job.status, failure=(job.execution_state.get("failure") or {}).get("category"),
                              actions=[s.decision.get("decision") for s in events],
                              origins=[s.outcome.get("decision_origin") for s in events],
                              dispatched="refresh_dispatched" in job.execution_state,
                              counted="refresh_counted" in job.execution_state, budget=budget["max_tokens"],
                              balanced=balanced, usage=measured, tokens=task.prompt_tokens + task.completion_tokens,
                              publication_audit=publication_audit(job, task, events, record, site, calls),
                              elapsed_ms=round((time.perf_counter() - start) * 1000, 3)))
                probe.reap()

            with (patch.object(config, "ai_base_url", web["base"] + "/v1"),
                  patch.object(config, "ai_model", "simulated-local"),
                  patch.object(config, "ai_max_output_tokens", 768),
                  patch.object(config, "ai_ollama_context_tokens", 32768),
                  patch.object(config, "ai_context_windows", {"local": 32768}),
                  patch.object(config, "ai_provider_rpm", 500),
                  patch.object(config, "ai_provider_tpm", 1000000),
                  patch.object(config, "ai_ollama_native", native)):
                await exercise("reported", probe.TEACHERS[0])
                await exercise("mixed", probe.TEACHERS[1])
                versions = harness.discover(client, site)
                emit(dict(arm=arm, versions=len(versions)))
                if len(versions) == 1:
                    for tokens in budgets:
                        await exercise("pending", probe.TARGET, token_limit=tokens)
                    harness.review(client, versions[0], "approve")
                    if budgets:
                        for tokens in budgets:
                            await exercise("approved", probe.TARGET, token_limit=tokens)
                    else:
                        for phase in ("approved", "malformed", "next-task"):
                            await exercise(phase, probe.TARGET, limit=2)


if __name__ == "__main__":
    probe.run = run
    probe.main()
