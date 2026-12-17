"""A frozen paired challenge against the actual durable website-agent path."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace

import pytest

from app.agent.contracts import Decision, Verification
from app.agent.runner import AgentRunner
from app.db import Job, transaction
from app.jobs import claim
from test_agent import agent_config, new_task  # noqa: F401


@pytest.mark.parametrize("research, text, second, expected", [
    (False, "Cedar costs €10.", "Maple costs €15.", True),
    (False, "Cedar costs €15.", "Maple costs €15.", False),
    (False, 'Cedar is "available offline".', "Maple costs €15.", False),
    (False, "Cedar costs €10.", "Cedar costs €15.", False),
    (True, "Cedar costs €10.", "Cedar costs €15.", False),
    (True, "Cedar costs €10.", "Maple costs €15.", True),
    (True, "Cedar costs €15.", "Maple costs €15.", False),
    (True, "Cedar costs €10.", "Cedar costs €10.", True),
])
async def test_paired_completion(client, target, agent_config, research, text, second, expected):  # noqa: F811
    new_task(client, target, objective="Determine the price of Cedar.", memory_enabled=False)
    runner = AgentRunner(*claim())
    runner.research_mode = research
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=target["base_url"]))
    runner.memory["evidence"] = [
        {"id": k, "step_id": i, "quote": quote, "url": target["base_url"] + k}
        for i, (k, quote) in enumerate([("a", "Cedar costs €10."), ("b", second)], 1)
    ]
    runner.memory["execution_route"] = {"name": "research" if research else "general"}
    await runner.prepare_plan({"url": target["base_url"]})
    calls = []

    async def confident(kind, payload, schema):
        calls.append(kind)
        return Verification(complete=True, explanation="All criteria met", checks=[
            {"criterion": criterion, "met": True, "evidence_ids": ["a"]}
            for criterion in payload["success_criteria"]
        ])

    async def checkpoint(_controller):
        pass

    runner.ask_model, runner.checkpoint = confident, checkpoint
    answer = Decision(observation="Read prices", reason="Cite observed price", confidence=1,
                      decision="COMPLETE", expected_result="Supported claim",
                      claims=[{"text": text, "evidence_ids": ["a"]}])
    start = time.perf_counter()
    try:
        result = await runner.complete(answer)
        accepted = result["verification"]["complete"]
    except ValueError as exc:
        assert "Goal verification incomplete" in str(exc)
        accepted = False
    record = {"mode": "research" if research else "general", "claim": text, "second": second,
              "expected": expected, "accepted": accepted, "calls": calls,
              "ms": round(1000 * (time.perf_counter() - start), 3),
              "review": runner.memory.get("claim_review")}
    if path := os.getenv("ADBOT_REVIEW_RECEIPT"):
        with Path(path).open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(record) + "\n")
    assert accepted == expected
    assert calls == ["verify"]


def test_atomic_review_limit_under_contention(client, target, agent_config):  # noqa: F811
    from app.agent.claim_review import reserve

    new_task(client, target, max_steps=2)
    job_id, token = claim()
    AgentRunner(job_id, token)

    def attempt(_):
        try:
            return reserve(job_id, token)
        except ValueError as exc:
            assert "budget exhausted" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        accepted = [r for r in pool.map(attempt, range(8)) if r]
    assert sorted(accepted) == [(2, 4), (4, 4)]
    with transaction() as session:
        assert session.get(Job, job_id).execution_state["review_units"] == 4
        session.get(Job, job_id).cancel_requested = True
    with pytest.raises(asyncio.CancelledError):
        reserve(job_id, token)
    with pytest.raises(InterruptedError):
        reserve(job_id, "old-token")


@pytest.mark.parametrize("change", ["quote", "url", "step_id", "id", "unknown", "partial", "check", "plan", "missing"])
def test_publication_needs_a_matching_checkpoint(change):
    from app.agent.claim_review import publishable
    source = {"id": "a", "url": "https://test.invalid", "quote": "Cedar costs €10.",
              "step_id": 1, "verification_status": "verified"}
    result = {"evidence": [dict(source)], "claims": [{"text": source["quote"], "evidence_ids": ["a"]}],
              "verification": {"complete": True, "checks": [{"met": True, "evidence_ids": ["a"]}]}}
    memory = {"evidence": [source], "planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}}
    assert publishable(result, memory)
    if change == "unknown":
        source["verification_status"] = "candidate"
    elif change == "check":
        result["verification"]["checks"] = [None]
    elif change == "plan":
        memory["planning"] = {}
    elif change == "partial":
        result["partial"] = True
    elif change == "missing":
        memory["evidence"] = []
    else:
        result["evidence"][0][change] = "different"
    assert not publishable(result, memory)


def test_pending_pause_never_releases_review_units(client, target, agent_config):  # noqa: F811
    from app.agent.claim_review import reserve
    from app.db import AgentTask
    new_task(client, target)
    job_id, token = claim()
    AgentRunner(job_id, token)
    with transaction() as session:
        session.get(Job, job_id).pause_requested = True
    assert reserve(job_id, token) is None
    with transaction() as session:
        job = session.get(Job, job_id)
        assert not job.execution_state.get("review_units")
        job.pause_requested = False
        task = session.get(AgentTask, job_id)
        task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": 1}}
    with pytest.raises(TimeoutError):
        reserve(job_id, token)


def test_publication_receipt_covers_exact_claim_text_and_output():
    from app.agent.claim_review import completion_digest, publishable
    row = {"id": "a", "quote": "Cedar costs €10.", "url": "https://example.invalid",
           "step_id": 2, "verification_status": "verified"}
    task = {"planning": {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}, "evidence": [row]}
    result = {"claims": [{"text": row["quote"], "evidence_ids": ["a"]}], "evidence": [dict(row)],
              "verification": {"complete": True, "checks": [{"met": True, "evidence_ids": ["a"]}]}}
    assert not publishable(result, task, require_receipt=True)
    task["completion_digest"] = completion_digest(result)
    assert publishable(result, task, require_receipt=True)
    result["claims"][0]["text"] = "Cedar costs €19."
    assert not publishable(result, task)
    task.pop("completion_digest")
    assert not publishable(result, task)


@pytest.mark.parametrize(("statement_text", "other", "veto"), [
    ("Cedar costs €10.", "Maple costs €15.", False),
    ("Cedar costs €15.", "Maple costs €15.", True),
    ('Cedar is "available offline".', "Maple costs €15.", True),
    ("Cedar costs €10.", "Cedar costs €15.", True),
    ("Cedar costs €10.", "Cedar costs €10.", False),
])
async def test_serial_and_delegated_checks_agree(client, target, agent_config, statement_text, other, veto, monkeypatch):  # noqa: F811
    """Ablate scheduling and durable admission, holding both evidence checks fixed."""
    from app.agent.claim_review import review
    from app.agent.contracts import Claim

    new_task(client, target, objective="Determine the price of Cedar.", memory_enabled=False)
    runner = AgentRunner(*claim())
    evidence = {"a": {"quote": "Cedar costs €10."}, "b": {"quote": other}}
    statement = Claim(text=statement_text, evidence_ids=["a"])
    criterion = "Claim 1: " + statement_text
    outputs = []
    for delegate in (False, True):
        if delegate:
            monkeypatch.setattr("app.agent.claim_review.delegate_review", lambda *_: True)
        context = runner
        checks = Verification(complete=True, explanation="Fixture", checks=[
            {"criterion": criterion, "met": True, "evidence_ids": ["a"]}])
        started = time.perf_counter()
        findings = await review(context, [statement], checks, {criterion}, evidence)
        elapsed = time.perf_counter() - started
        outputs.append({"mode": context.memory["claim_review"]["mode"], "veto": bool(findings),
                        "elapsed_ms": round(1000 * elapsed, 4), "findings": findings})
    if path := os.getenv("ADBOT_REVIEW_ABLATION"):
        with Path(path).open("a", encoding="utf-8") as fp:
            fp.write(json.dumps({"claim": statement_text, "other": other, "expected_veto": veto, "runs": outputs}) + "\n")
    assert [row["mode"] for row in outputs] == ["inline", "paired"]
    assert outputs[0]["findings"] == outputs[1]["findings"]
    assert outputs[0]["veto"] == veto


def test_coordination_is_reserved_for_larger_reviews():
    from app.agent.claim_review import delegate_review

    pair = (("a", "valid"), ("b", "disputed"))
    assert not delegate_review((1,), pair)
    assert delegate_review((1, 2), pair)
    assert delegate_review((1,), pair + (("c", "another"),))
    assert delegate_review((1,), (("a", "x" * 4097),))
    assert not delegate_review((), pair)
