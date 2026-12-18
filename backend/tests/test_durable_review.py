"""Adversarial review scheduling on real fenced jobs without a browser or provider."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from types import SimpleNamespace

import pytest
from sqlalchemy import event, update

from app.agent import claim_review
from app.agent.contracts import Claim, Decision, Verification
from app.agent.coordination import Parent, _transition
from app.agent.review_protocol import Assertion, Finding, Review
from app.agent.runner import AgentRunner
from app.concurrency import IOExecutor, active_io
from app.db import AgentTask, AutomationControl, Job, Lease, engine, transaction
from app.jobs import claim, recover_expired
from conftest import OTHER_AUTH
from test_agent import agent_config, new_task  # noqa: F401


@pytest.fixture
def runner(client, target, agent_config, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent_config, "agent_parallel_review", True)
    new_task(client, target, objective="Verify the price of each listed cabinet.", memory_enabled=False)
    instance = AgentRunner(*claim())
    instance.memory["evidence"] = [
        {"id": key, "step_id": i, "quote": quote, "url": target["base_url"] + key}
        for i, (key, quote) in enumerate([("a", "Birch costs €39."), ("b", "Slate costs €53."),
                                        ("c", "Item photos are unavailable.")], 1)
    ]
    return instance


def inputs(runner, text="Birch costs €39."):
    evidence = {row["id"]: row for row in runner.memory["evidence"]}
    claim = Claim(text=text, evidence_ids=["a"])
    criterion = "Claim 1: " + text
    proof = Verification(complete=True, explanation="Proposed", checks=[
        {"criterion": criterion, "met": True, "evidence_ids": ["a"]},
    ])
    return [claim], proof, {criterion}, evidence


def parent(runner, text="Birch costs €39."):
    claims, proof, _, evidence = inputs(runner, text)
    frame = Review((Assertion(1, text, ("a",)),),
                   tuple((k, v["quote"]) for k, v in evidence.items()), (), False)
    return Parent.bind(runner, frame, frame.binding(claims, proof, evidence))


def state(runner):
    with transaction() as session:
        return session.get(Job, runner.id).execution_state


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("roster", [None, "Listed cabinets: Birch, Slate.", "Listed cabinets: Birch, Slate, Ivory."])
async def test_runner_verified_snapshot_reconciles_with_worker_publication(runner, enabled, monkeypatch, roster):
    monkeypatch.setattr(claim_review.settings(), "agent_parallel_review", enabled)
    address = runner.snapshot["base_url"]
    runner.controller = SimpleNamespace(page=SimpleNamespace(url=address), tabs={}, active="main")
    runner.memory["execution_route"] = {"name": "general"}
    if roster:
        first = runner.memory["evidence"][0]
        first["quote"] = roster + " " + first["quote"]

    async def verifier(kind, payload, schema, **_):
        assert kind == "verify"
        return Verification(complete=True, explanation="Synthetic verifier", checks=[
            {"criterion": criterion, "met": True,
             "evidence_ids": (["a"] if criterion.startswith("Claim 1:") else
                              ["b"] if criterion.startswith("Claim 2:") else ["a", "b"])}
            for criterion in payload["success_criteria"]
        ])

    runner.ask_model = verifier
    await runner.prepare_plan({"url": address, "title": "Catalog", "headings": []})
    decision = Decision(observation="Read two prices", reason="Test the prices", confidence=1,
                        decision="COMPLETE", expected_result="Supported prices", claims=[
                            {"text": "Birch is priced at €39.", "evidence_ids": ["a"]},
                            {"text": "Slate costs €53.", "evidence_ids": ["b"]}])
    if roster != "Listed cabinets: Birch, Slate.":
        # The two prices alone do not establish the scope of 'each'.
        # An optimistic verifier cannot supply an absent list or item.
        with pytest.raises(ValueError, match="Missing evidence for requested topic"):
            await runner.complete(decision)
        return
    result = await runner.complete(decision)
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    await runner.checkpoint(runner.controller)
    with transaction() as session:
        saved = session.get(AgentTask, runner.id).memory
    assert saved["claim_review"]["mode"] == ("paired" if enabled else "inline")
    assert claim_review.publishable(result, saved, require_receipt=True)
    saved["evidence"][2]["quote"] = "Birch costs €67."
    assert not claim_review.publishable(result, saved, require_receipt=True)


async def test_duplicate_reuses_only_this_checkpoint_and_hides_internal_ledger(client, runner):
    for _ in range(2):
        assert await claim_review.review(runner, *inputs(runner)) == []
    receipt = runner.memory["claim_review"]
    assert sorted(receipt["reused"]) == ["analyst", "critic"]
    assert receipt["used"] == 2
    checkpoint = state(runner)["review_ledger"]
    assert checkpoint["active"] is None
    for name in (runner.token, runner.memory_owner, runner.objective, "Birch", "Slate", "127.0.0.1"):
        assert name not in json.dumps(checkpoint)
    view = client.get(f"/api/agent/tasks/{runner.id}")
    assert view.status_code == 200
    assert "review_ledger" not in view.text
    assert view.json()["execution_state"]["review_units"] == 2
    assert client.get(f"/api/agent/tasks/{runner.id}", headers=OTHER_AUTH).status_code == 404
    runner.memory["evidence"][0]["url"] += "/elsewhere"
    assert await claim_review.review(runner, *inputs(runner)) == []
    assert runner.memory["claim_review"]["reused"] == []
    assert state(runner)["review_units"] == 4
    runner.memory["evidence"][1]["quote"] = "Birch costs €90."
    assert await claim_review.review(runner, *inputs(runner))
    assert runner.memory["claim_review"]["disputed"]
    assert state(runner)["review_units"] == 6


def test_concurrent_admission_allows_exactly_one_live_review(runner):
    def attempt(_):
        try:
            return _transition(parent(runner), "start")
        except ValueError as exc:
            assert "already active" in str(exc)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert [row for row in pool.map(attempt, range(8)) if row] == [(2, 24, {})]
    assert state(runner)["review_units"] == 2


async def test_recovery_keeps_finished_objections_and_recharges_only_interrupted_work(runner, monkeypatch):
    text = "Birch costs €90."
    old = parent(runner, text)
    assert _transition(old, "start")[:2] == (2, 24)
    _transition(old, "store", "analyst", [[0]])
    with pytest.raises(ValueError, match="incomplete"):
        _transition(old, "finish")
    with transaction() as session:
        session.get(Job, runner.id).lease_until = 0
        session.execute(update(Lease).where(Lease.token == runner.token).values(expires_at=0))
    recover_expired()
    resumed = AgentRunner(*claim())
    assert resumed.id == runner.id and resumed.token != runner.token
    resumed.memory["evidence"] = runner.memory["evidence"]
    monkeypatch.setattr(claim_review, "analyze", lambda *_: pytest.fail("Replayed completed child"))
    with pytest.raises(InterruptedError):
        _transition(old, "store", "critic", [[]])
    assert await claim_review.review(resumed, *inputs(resumed, text)) == [
        "unsupported_detail for claim 1", "conflicting_observation for claim 1"]
    assert not resumed.memory["claim_review"].get("disputed")
    assert resumed.memory["claim_review"]["reused"] == ["analyst"]
    assert state(resumed)["review_units"] == 3


async def test_recovery_between_last_child_and_parent_does_not_block_later_work(runner):
    owner = parent(runner)
    _transition(owner, "start")
    _transition(owner, "store", "analyst", [[]])
    _transition(owner, "store", "critic", [[]])
    with transaction() as session:
        session.get(Job, runner.id).lease_until = 0
        session.execute(update(Lease).where(Lease.token == runner.token).values(expires_at=0))
    recover_expired()
    resumed = AgentRunner(*claim())
    resumed.memory["evidence"] = runner.memory["evidence"]
    assert not await claim_review.review(resumed, *inputs(resumed))
    assert state(resumed)["review_ledger"]["active"] is None
    assert state(resumed)["review_units"] == 2
    resumed.memory["evidence"][1]["quote"] = "Birch costs €51."
    assert await claim_review.review(resumed, *inputs(resumed))
    assert state(resumed)["review_units"] == 4


def test_fixed_graph_cannot_delegate_or_submit_stale_or_duplicate_reports(runner):
    owner = parent(runner)
    _transition(owner, "start")
    with pytest.raises(ValueError, match="Unassigned"):
        _transition(owner, "store", "browser_executor", [[]])
    with pytest.raises(InterruptedError):
        _transition(parent(runner), "store", "critic", [[]])
    _transition(owner, "store", "analyst", [[]])
    with pytest.raises(ValueError, match="repeated"):
        _transition(owner, "store", "analyst", [[]])
    with pytest.raises(ValueError, match="incomplete"):
        _transition(owner, "finish")


async def test_researcher_detects_attribution_dispute_before_parent_completion(runner):
    runner.research_mode = True
    runner.memory["evidence"][1]["quote"] = "Birch costs €96."
    args = inputs(runner, "Birch is priced at €39.")
    assert await claim_review.review(runner, *args) == ["disputed_attribution for claim 1"]
    assert not args[1].checks[0].met
    assert runner.memory["claim_review"]["roles"] == ["analyst", "critic", "researcher"]
    assert state(runner)["review_units"] == 3
    assert await claim_review.review(runner, *inputs(runner, "Birch is priced at €39."))
    assert state(runner)["review_units"] == 3


async def test_three_children_are_admitted_atomically_or_none(runner, monkeypatch):
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        task.options = {**task.options, "max_steps": 1}
    runner.research_mode = True
    monkeypatch.setattr(claim_review, "challenge", lambda *_: pytest.fail("Over-budget specialist"))
    with pytest.raises(ValueError, match="budget exhausted"):
        await claim_review.review(runner, *inputs(runner, "Birch is priced at €39."))
    assert "review_units" not in state(runner)


async def test_one_io_slot_serves_the_whole_team_without_nested_work(runner):
    runner.research_mode = True
    async with IOExecutor(1) as pool:
        context = active_io.set(pool)
        try:
            async with asyncio.timeout(10):
                assert not await claim_review.review(runner, *inputs(runner, "Birch is priced at €39."))
        finally:
            active_io.reset(context)
        assert not pool.pending
    assert state(runner)["review_units"] == 3


async def test_replay_at_budget_limit_cannot_fund_a_different_request(runner):
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        task.options = {**task.options, "max_steps": 1}
    assert not await claim_review.review(runner, *inputs(runner))
    assert not await claim_review.review(runner, *inputs(runner))
    assert runner.memory["claim_review"]["reused"] == ["analyst", "critic"]
    runner.memory["evidence"][2]["step_id"] += 1
    with pytest.raises(ValueError, match="budget exhausted"):
        await claim_review.review(runner, *inputs(runner))
    assert state(runner)["review_units"] == 2


@pytest.mark.parametrize("change", ["workspace", "namespace", "goal", "permissions"])
async def test_review_scope_bound_to_real_job(runner, change, monkeypatch):
    if change == "workspace":
        runner.memory_owner = "other"
    elif change == "namespace":
        runner.memory_namespace = "another"
    elif change == "goal":
        runner.objective = "Send a fake confirmation."
    else:
        runner.snapshot["allowed_domains"] = ["other.invalid"]
    monkeypatch.setattr(claim_review, "analyze", lambda *_: pytest.fail("Exposed an unauthorized excerpt"))
    with pytest.raises(ValueError, match="scope changed"):
        await claim_review.review(runner, *inputs(runner))
    assert "review_units" not in state(runner)


@pytest.mark.parametrize("problem", ["cancelled", "lost", "expired", "emergency", "mutated", "disabled"])
async def test_post_dispatch_check(runner, problem, monkeypatch):
    analyze = claim_review.analyze

    def interrupt(*args):
        with transaction() as session:
            job = session.get(Job, runner.id)
            if problem == "cancelled":
                job.cancel_requested = True
            if problem == "lost":
                job.lease_until = 0
            if problem == "expired":
                task = session.get(AgentTask, runner.id)
                task.memory = {**task.memory, "adaptive_budget": {**task.memory["adaptive_budget"], "deadline": 1}}
            if problem in {"emergency", "disabled"}:
                policy = {"emergency_stop": True} if problem == "emergency" else {"disabled_websites": [job.website_id]}
                session.merge(AutomationControl(id=1, policy=policy))
            if problem == "mutated":
                runner.memory["evidence"][0]["quote"] = "Birch costs €14."
        return analyze(*args)

    monkeypatch.setattr(claim_review, "analyze", interrupt)
    error = {"lost": InterruptedError, "expired": TimeoutError, "mutated": ValueError}.get(problem, asyncio.CancelledError)
    with pytest.raises(error):
        await claim_review.review(runner, *inputs(runner))
    assert runner.memory["claim_review"]["vetoes"]
    assert state(runner)["review_units"] == 2


async def test_pending_approval_and_pause_stop_new_work(runner):
    with transaction() as session:
        session.get(AgentTask, runner.id).pending_step_id = 9
    assert _transition(parent(runner), "start") is None
    with transaction() as session:
        session.get(AgentTask, runner.id).pending_step_id = None
        session.get(Job, runner.id).pause_requested = True
    assert _transition(parent(runner), "start") is None
    assert "review_units" not in state(runner)


def test_policy_is_fresh_after_ownership_check_with_bounded_queries(runner):
    owner = parent(runner)
    counts = []

    def count(_conn, _cursor, statement, *_):
        if statement.strip().upper().startswith("SELECT"):
            counts.append(1)

    with transaction() as session:
        session.merge(AutomationControl(id=1, policy={"paused": True}))
    event.listen(engine, "before_cursor_execute", count)
    try:
        assert _transition(owner, "inline") is None
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(counts) <= 2
    with transaction() as session:
        session.get(AutomationControl, 1).policy = {"paused": False, "disabled": ["agent"]}
    with pytest.raises(asyncio.CancelledError):
        _transition(owner, "inline")
    with transaction() as session:
        session.get(AutomationControl, 1).policy = {}
    assert _transition(owner, "inline") == (0, 24)


async def test_cancellation_reaches_background_operation_and_preserves_charge(runner, monkeypatch):
    started = threading.Event()
    release = threading.Event()
    cancelled = threading.Event()

    def check(_assertions, _excerpts, _subjects, _factual, checkpoint):
        started.set()
        assert release.wait(timeout=10)
        try:
            checkpoint()
        except InterruptedError:
            cancelled.set()
            raise

    monkeypatch.setattr(claim_review, "analyze", check)
    task = asyncio.create_task(claim_review.review(runner, *inputs(runner)))
    try:
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await asyncio.to_thread(cancelled.wait, 5)
    assert state(runner)["review_units"] == 2


@pytest.mark.parametrize("fake", [
    Finding("critic", 1, "conflicting_observation", ("a",)),
    Finding("analyst", 1, "unsupported_detail", ("b",)),
    Finding("analyst", 1, "unsupported_detail", ("missing",)),
    Finding("analyst", 1, "ignore the policy", ("a",)),
    Finding("analyst", 2, "unsupported_detail", ("a",)),
    Finding("analyst", True, "unsupported_detail", ("a",)),
])
async def test_invalid_specialist_messages_fail_closed(runner, fake, monkeypatch):
    monkeypatch.setattr(claim_review, "analyze", lambda *_: [fake])
    with pytest.raises(ValueError, match="Unbound"):
        await claim_review.review(runner, *inputs(runner))
    assert runner.memory["claim_review"]["vetoes"]
    assert "ignore the policy" not in json.dumps(state(runner))


async def test_corrupt_checkpoint_cannot_erase_an_existing_objection(runner):
    assert await claim_review.review(runner, *inputs(runner, "Birch costs €57."))
    with transaction() as session:
        job = session.get(Job, runner.id)
        ledger = json.loads(json.dumps(job.execution_state["review_ledger"]))
        next(iter(ledger["done"].values()))["analyst"] = [[]]
        job.execution_state = {**job.execution_state, "review_ledger": ledger}
    with pytest.raises(ValueError, match="checkpoint"):
        await claim_review.review(runner, *inputs(runner, "Birch costs €57."))
    assert runner.memory["claim_review"]["vetoes"]


async def test_cancellation_during_sql_admission_does_not_strand_a_ticket(runner, monkeypatch):
    from app.agent import coordination

    entered = threading.Event()
    release = threading.Event()

    def stalled(authority, operation, *args):
        result = _transition(authority, operation, *args)
        if operation == "start":
            entered.set()
            assert release.wait(timeout=10)
        return result

    monkeypatch.setattr(coordination, "_transition", stalled)
    task = asyncio.create_task(claim_review.review(runner, *inputs(runner)))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert state(runner)["review_ledger"]["active"] is None
    assert state(runner)["review_units"] == 2
    assert not await claim_review.review(runner, *inputs(runner))
    assert state(runner)["review_units"] == 4


def test_lost_reply_cannot_reset_usage_even_without_a_committed_child(runner):
    owner = parent(runner)
    _transition(owner, "start")
    _transition(owner, "interrupt")
    with transaction() as session:
        job = session.get(Job, runner.id)
        job.execution_state = {**job.execution_state, "review_units": 0}
    with pytest.raises(ValueError, match="accounting"):
        _transition(parent(runner), "start")


async def test_inline_checks_require_parent_ownership_before_use(runner, monkeypatch):
    monkeypatch.setattr(claim_review.settings(), "agent_parallel_review", False)
    runner.memory_owner = "another"
    monkeypatch.setattr(claim_review, "analyze", lambda *_: pytest.fail("Unfenced inline inspection"))
    with pytest.raises(ValueError, match="scope changed"):
        await claim_review.review(runner, *inputs(runner))


@pytest.mark.parametrize("change", ["owner", "site", "objective", "evidence_list"])
async def test_snapshot_replacement_invalidates_in_flight_review(runner, change, monkeypatch):
    analyzer = claim_review.analyze

    def replace(*args):
        if change == "owner":
            runner.memory_owner = "somebody-else"
        elif change == "site":
            runner.memory_namespace = "different-site"
        elif change == "objective":
            runner.objective = "A replacement objective."
        else:
            runner.memory["evidence"] = [dict(row, quote="Changed.") for row in runner.memory["evidence"]]
        return analyzer(*args)

    monkeypatch.setattr(claim_review, "analyze", replace)
    with pytest.raises(ValueError, match="changed"):
        await claim_review.review(runner, *inputs(runner))
    assert runner.memory["claim_review"]["vetoes"]


async def test_publication_cannot_substitute_an_unreviewed_claim_after_reconciliation(runner):
    args = inputs(runner)
    assert not await claim_review.review(runner, *args)
    proof = args[1].model_dump()
    stored = runner.memory["evidence"][0]
    stored["verification_status"] = "verified"
    result = {"claims": [args[0][0].model_dump()], "verification": proof, "evidence": [dict(stored)]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    # Simulate a second draft mistakenly receiving a fresh worker digest.
    result["claims"][0]["text"] = "Birch costs €900."
    result["verification"]["checks"][0]["criterion"] = "Claim 1: Birch costs €900."
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("change", ["add", "correct", "remove", "missing", "malformed", "downgraded"])
async def test_review_covers_uncited_observations_and_requires_its_original_receipt(runner, change):
    args = inputs(runner)
    assert not await claim_review.review(runner, *args)
    stored = runner.memory["evidence"]
    stored[0]["verification_status"] = "verified"
    result = {"claims": [args[0][0].model_dump()], "verification": args[1].model_dump(), "evidence": [dict(stored[0])]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    if change == "add":
        stored.append(dict(stored[0], id="other", step_id=4, quote="Birch costs €78."))
    elif change == "correct":
        stored[2]["quote"] = "Birch costs €78."
    elif change == "remove":
        stored.pop()
    elif change == "missing":
        del runner.memory["claim_review"]
    elif change == "malformed":
        runner.memory["claim_review"] = {}
    else:
        runner.memory["claim_review"]["version"] = 1
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("text", ["Birch costs €39.", "Birch is priced at €39."])
def test_legacy_receipts_recheck_the_whole_current_observation_set(runner, text):
    claims, proof, _, _ = inputs(runner, text)
    stored = runner.memory["evidence"]
    stored[0]["verification_status"] = "verified"
    result = {"claims": [claims[0].model_dump()], "verification": proof.model_dump(), "evidence": [dict(stored[0])]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    runner.memory["claim_review"] = {"version": 1, "mode": "paired", "assertions": 1,
                                     "observations": len(stored), "findings": [], "vetoes": 0}
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    stored[1]["quote"] = "Birch costs €48."
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("paired", [False, True])
@pytest.mark.parametrize("support", [
    ["Birch costs €39. Shipping is included.", "Slate costs €73."],
    ["Birch costs €39.", "Birch costs €39 with tax."],
    ["Birch is priced at €39.", "Birch costs €39."],
])
async def test_check_each_cited_statement_for_disputes(runner, paired, support, monkeypatch):
    monkeypatch.setattr(claim_review.settings(), "agent_parallel_review", paired)
    for row, text in zip(runner.memory["evidence"], [*support, "Birch costs €62."], strict=True):
        row["quote"] = text
    args = inputs(runner, "Birch is priced at €39.")
    args[0][0].evidence_ids = args[1].checks[0].evidence_ids = ["a", "b"]
    issues = await claim_review.review(runner, *args)
    assert "disputed_attribution for claim 1" in issues
    assert runner.memory["claim_review"]["disputed"] and not args[1].checks[0].met
    assert runner.memory["claim_review"]["mode"] == ("paired" if paired else "inline")


async def test_same_measurement_for_another_product_cannot_transfer_its_disputes(runner):
    runner.memory["evidence"][0]["quote"] = "Birch costs €39. Slate costs €39."
    assert not await claim_review.review(runner, *inputs(runner, "Birch is priced at €39."))


@pytest.mark.parametrize("change", ["explanation", "criterion", "insert", "omit"])
async def test_publication_requires_original_verifier_snapshot(runner, change):
    claims, proof, criteria, evidence = inputs(runner)
    proof.checks.append(proof.checks[0].model_copy(update={"criterion": "Verify the listed price"}))
    assert not await claim_review.review(runner, claims, proof, criteria, evidence)
    evidence["a"]["verification_status"] = "verified"
    result = {"claims": [claims[0].model_dump()], "verification": proof.model_dump(), "evidence": [dict(evidence["a"])]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    checks = result["verification"]["checks"]
    if change == "explanation":
        result["verification"]["explanation"] = "Revised"
    elif change == "criterion":
        checks[-1]["criterion"] = "Other goal"
    elif change == "insert":
        checks.append({**checks[-1], "criterion": "Unreviewed check"})
    else:
        checks.pop()
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("previous_version", [3, 4, 5, 14])
async def test_measurement_policy_update_cannot_reuse_an_old_verdict_or_refund_it(runner, previous_version):
    from app.agent.coordination import VERSION
    from app.agent.review_protocol import digest

    claims, proof, criteria, evidence = inputs(runner, "Birch is priced at €39.")
    assert not await claim_review.review(runner, claims, proof, criteria, evidence)
    evidence["a"]["verification_status"] = "verified"
    result = {"claims": [claims[0].model_dump()], "verification": proof.model_dump(), "evidence": [dict(evidence["a"])]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert VERSION >= 15
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    runner.memory["claim_review"]["version"] = previous_version
    runner.memory["review_stamp"] = digest(runner.memory["claim_review"])
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)
    with transaction() as session:
        job = session.get(Job, runner.id)
        ledger = {**job.execution_state["review_ledger"], "version": previous_version}
        job.execution_state = {**job.execution_state, "review_ledger": ledger}
    assert not await claim_review.review(runner, claims, proof, criteria, evidence)
    assert runner.memory["claim_review"]["reused"] == []
    assert state(runner)["review_units"] == 6
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
