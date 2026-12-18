"""Independent bounded lease, provenance and durable review tests.

No browser, provider, network, evaluator files or private workspace needed.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from benchmark_stage4_coordination import prepare, start  # noqa: E402


def synthetic(case="price"):
    from app.agent.contracts import Claim

    texts = ("Pecan costs €66.", "Cypress costs €55.", "Orchid costs €18.", "Pecan costs €72.")
    runner, _, evidence = prepare((case, None, (), texts))
    claims = [Claim(text="Pecan costs 20% more than Cypress.", evidence_ids=["1", "2"]),
              Claim(text="Orchid is priced at €18.", evidence_ids=["3"])]
    return runner, claims, evidence


def request(inputs):
    from app.agent.contracts import Verification

    runner, claims, evidence = inputs
    rules = {f"Claim {n}: {c.text}": c.evidence_ids for n, c in enumerate(claims, 1)}
    proof = Verification(complete=True, explanation="Agree with each submitted claim", checks=[
        {"criterion": name, "met": True, "evidence_ids": ids} for name, ids in rules.items()
    ])
    return runner, claims, proof, set(rules), evidence


def binding(inputs):
    from app.agent.coordination import Parent
    from app.agent.review_protocol import Assertion, Review

    runner, claims, proof, _, evidence = request(inputs)
    assertions = tuple(Assertion(i, c.text, tuple(c.evidence_ids)) for i, c in enumerate(claims, 1))
    observations = tuple((k, v["quote"]) for k, v in evidence.items())
    review = Review(assertions, observations, (), True)
    parent = Parent.bind(runner, review, review.binding(claims, proof, evidence))
    return parent, review


def ledger(inputs):
    from app.db import Job, transaction

    with transaction() as session:
        return dict(session.get(Job, inputs[0].id).execution_state)


def modify(inputs, table, **changes):
    from app.db import transaction

    with transaction() as session:
        target = session.get(table, inputs[0].id)
        for k, v in changes.items():
            setattr(target, k, v)


async def faults():
    from app.agent import claim_review
    from app.agent.coordination import _transition
    from app.agent.runner import AgentRunner
    from app.config import settings
    from app.db import Job, AgentTask
    from app.jobs import claim, recover_expired

    settings().agent_parallel_review = True
    ready = []

    def record(test, condition, **metrics):
        ready.append({"test": test, "ok": bool(condition), **metrics})

    def fails(exc, *args):
        try:
            _transition(*args)
        except exc:
            return True
        return False

    async def review(inputs):
        return await asyncio.wait_for(claim_review.review(*request(inputs)), timeout=8)

    inputs = synthetic()
    old, scope = binding(inputs)
    required = len(old.roles)
    assert required == 4 and set(old.roles) == {"critic", "analyst", "reconciler", "researcher"}
    assert _transition(old, "start")[0] == required
    _transition(old, "store", "reconciler", [[3], []])
    _transition(old, "store", "critic", [[], []])
    record("incomplete", fails(ValueError, old, "finish"))
    record("repeat", fails(ValueError, old, "store", "critic", [[], []]))
    record("nested_role", fails(ValueError, old, "store", "delegate", [[], []]))
    record("separate_ticket", fails(InterruptedError, replace(old, ticket="other"), "interrupt"))
    record("separate_workspace", fails(ValueError, replace(old, owner="other"), "finish"))
    serialized = json.dumps(ledger(inputs)["review_ledger"])
    private = (inputs[0].objective, inputs[0].token, inputs[0].memory_owner,
               inputs[0].memory_namespace, "Cypress", "Orchid", "Pecan", "https://")
    record("minimal_durable_projection", not any(word in serialized for word in private), bytes=len(serialized))
    modify(inputs, Job, lease_until=0)
    recover_expired()
    replacement = claim()
    assert replacement and replacement[0] == inputs[0].id
    recovered = AgentRunner(*replacement)
    recovered.research_mode = True
    recovered.memory["evidence"] = inputs[0].memory["evidence"]
    replay = (recovered, *inputs[1:])
    record("old_lease_fenced", fails(InterruptedError, old, "interrupt"))
    issues = await review(replay)
    receipt = recovered.memory["claim_review"]
    record("retain_prior_objection", set(receipt["reused"]) == {"critic", "reconciler"} and
           receipt["used"] == 6 and receipt["disputed"] and issues == ["disputed_operand for claim 1"],
           units=receipt["used"], reused=receipt["reused"])
    await review(replay)
    receipt = recovered.memory["claim_review"]
    record("all_reused", receipt["used"] == 6 and set(receipt["reused"]) == set(old.roles))
    replay[2]["4"]["url"] += "/new"
    await review(replay)
    receipt = recovered.memory["claim_review"]
    record("uncited_provenance", receipt["used"] == 10 and not receipt["reused"], units=receipt["used"])

    inputs = synthetic("admission")
    parent, review_scope = binding(inputs)
    gate = threading.Barrier(4)

    def submit(_):
        ticket = replace(parent, ticket=str(_))
        gate.wait(10)
        try:
            response = _transition(ticket, "start")
        except ValueError:
            return None
        return ticket if response else None

    with ThreadPoolExecutor(max_workers=4) as pool:
        winners = [r for r in pool.map(submit, range(4)) if r]
    record("four_contenders", len(winners) == 1 and ledger(inputs).get("review_units") == 4,
           admitted=len(winners), units=ledger(inputs).get("review_units"))
    first = winners[0]
    modify(inputs, Job, pause_requested=True)
    record("pause", _transition(first, "store", "critic", [[], []]) is None)
    modify(inputs, Job, pause_requested=False, cancel_requested=True)
    record("cancel", fails(asyncio.CancelledError, first, "store", "critic", [[], []]))
    _transition(first, "interrupt")
    record("cancel_no_refund", ledger(inputs)["review_ledger"]["active"] is None
           and ledger(inputs)["review_units"] == 4 and not ledger(inputs)["review_ledger"]["done"])
    wrong = [[[0], []], [[2, 2], []], [[], [3]], [[False], []], [[3]], [[4], []]]
    refused = 0
    for message in wrong:
        try:
            review_scope.decode("reconciler", message)
        except ValueError:
            refused += 1
    record("wrong_dependency", refused == len(wrong), refused=refused, attempts=len(wrong))

    inputs = synthetic("budget")
    parent, _ = binding(inputs)
    modify(inputs, AgentTask, options={"max_steps": 1})
    record("no_partial_admission", fails(ValueError, parent, "start") and "review_units" not in ledger(inputs))
    modify(inputs, AgentTask, options={"max_steps": 2})
    await review(inputs)
    await review(inputs)
    record("admit_exact_cost", ledger(inputs).get("review_units") == 4 and
           len(inputs[0].memory["claim_review"]["reused"]) == 4)
    inputs[2]["2"]["step_id"] += 5
    denied = False
    try:
        await review(inputs)
    except ValueError:
        denied = True
    record("exhausted_changed_provenance", denied and ledger(inputs).get("review_units") == 4
           and inputs[0].memory["claim_review"].get("mode") == "pending")

    inputs = synthetic("mutation")
    original = claim_review.reconcile_operands

    def changed(*args):
        value = original(*args)
        inputs[2]["4"]["quote"] = "Cypress costs €55."
        return value

    denied = False
    with patch.object(claim_review, "reconcile_operands", changed):
        try:
            await review(inputs)
        except ValueError:
            denied = True
    first_units = ledger(inputs)["review_units"]
    record("changed_while_reviewing", denied and inputs[0].memory["claim_review"]["mode"] == "pending")
    await review(inputs)
    receipt = inputs[0].memory["claim_review"]
    record("rerun_after_mutation", receipt["used"] == first_units + 4 and not receipt["reused"]
           and not receipt["vetoes"])
    return ready


async def main():
    from app.concurrency import IOExecutor, active_io

    async with IOExecutor(4) as pool:
        handle = active_io.set(pool)
        try:
            rows = await faults()
        finally:
            active_io.reset(handle)
    print(json.dumps({"checks": rows, "io_drained": not pool.pending}, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="review-scheduling-") as directory:
        engine = start(directory)
        try:
            asyncio.run(main())
        finally:
            engine.dispose()
