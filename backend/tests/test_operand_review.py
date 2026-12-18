"""Independent disputes about the inputs to a derived numerical conclusion."""

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.agent import claim_review
from app.agent.contracts import Claim, Verification
from app.agent.coordination import Parent, _transition
from app.agent.review_protocol import Assertion, Finding, Review, digest
from app.agent.runner import AgentRunner
from app.db import AgentTask, Job, Lease, transaction
from app.jobs import claim, recover_expired
from app.research.graph import Observations, reconcile
from test_durable_review import runner, state  # noqa: F401
from test_agent import agent_config  # noqa: F401


def inputs(worker, proposal, observations):
    rows = {row["id"]: {**row, "quote": text} for row, text in
            zip(worker.memory["evidence"], observations, strict=True)}
    worker.memory["evidence"] = list(rows.values())
    claim = Claim(text=proposal, evidence_ids=["a", "b"])
    rule = "Claim 1: " + proposal
    proof = Verification(complete=True, explanation="Synthetic favorable vote", checks=[
        {"criterion": criterion, "met": True, "evidence_ids": ["a", "b"]} for criterion in ("objective", rule)
    ])
    return [claim], proof, {rule}, rows


@pytest.mark.parametrize("comparison,left,right,other,dispute", [
    ("Juniper costs 50% more than Thorn.", "Juniper costs €90.", "Thorn costs €60.", "Thorn costs €50.", True),
    ("Juniper costs 50% more than Thorn.", "Juniper costs €90.", "Thorn costs €60.", "Thorn costs €60.", False),
    ("Juniper is costlier than Thorn.", "Juniper costs €90.", "Thorn costs €60.", "Thorn costs €120.", True),
    ("Juniper is costlier than Thorn.", "Juniper costs €90.", "Thorn costs €60.", "Thorn costs €120 in 2020.", False),
    ("Mist weighs 1 kg less than Snow.", "Mist weighs 2 kg.", "Snow weighs 3 kg.", "Snow weighs 3 g.", True),
    ("Mist weighs 1 kg less than Snow.", "Mist weighs 2 kg.", "Snow weighs 3 kg.", "Snow weighs 3000 g.", False),
    ("Rill costs £20 more than Leaf.", "Rill costs £85.", "Leaf costs £65.", "Leaf's price is £95.", True),
    ("Rill costs £20 more than Leaf.", "Rill costs £85.", "Leaf costs £65.", "Leaf's price was £95.", False),
])
async def test_objections_reach_the_browser_and_the_public_graph(comparison, left, right, other, dispute):
    worker = SimpleNamespace(memory={"evidence": [{"id": k} for k in "abc"]}, research_mode=True)
    args = inputs(worker, comparison, (left, right, other))
    worker.memory["research_partial"] = {"prior": True}
    problems = await claim_review.review(worker, *args)
    receipt = worker.memory["claim_review"]
    assert bool(problems) is dispute
    if dispute:
        assert receipt["disputed"] and not any(v.met for v in args[1].checks)
        assert receipt["findings"] == [{"role": "reconciler", "claim": 1, "problem": "disputed_operand",
                                       "evidence": ("c",)}]
        assert "research_partial" not in worker.memory
    else:
        assert worker.memory["research_partial"] == {"prior": True}
    observed = {key: {**row, "kind": "quote", "source_id": key} for key, row in args[3].items()}
    sources = {key: {"url": f"https://paper{key}.org", "independence_group": key} for key in observed}
    proposed = {"text": comparison, "kind": "fact", "evidence": ["a", "b"]}
    claims, graph, n, _ = reconcile([proposed], observed, sources)
    assert n == int(dispute)
    if dispute:
        assert {c["kind"] for c in claims} == {"excerpt"}
        assert graph["conflicts"] == [{"evidence": ["a", "b", "c"], "reason": "different_value"}]
    else:
        assert claims[0]["kind"] == "fact"


@pytest.mark.parametrize("quote,disputes", [
    ("The price of Slate is €19 per month.", True),
    ("Slate’s price is €19 monthly.", True),
    ("Slate is priced at €19 every month.", True),
    ("The monthly price of Slate is €19.", True),
    ("The price of Slate is €19.", False),
    ("The price of Slate is $19 per month.", False),
    ("Slate is priced at €19 a year.", False),
    ("The price of Slate Plus is €19 monthly.", False),
    ("The price of Slate is €19 monthly for families.", False),
    ("The price of Slate is €19 monthly in 2021.", False),
    ("Slate costs €19 per month if three units are ordered.", False),
    ("Delivery for Slate costs €19 monthly.", False),
    ("Slate previously cost €19 monthly.", False),
    ("Is Slate priced at €19 monthly?", False),
])
def test_counterprice_accounts_for_full_subject_basis_and_period(quote, disputes):
    index = Observations({"x": {"quote": quote}})
    assert bool(index.contrary("Slate costs €11 monthly.")) is disputes


@pytest.mark.parametrize("source,other,disputes", [
    ("Birch costs €18 in 2023.", "In 2023, the price of Birch is €24.", True),
    ("Birch costs €18 in 2023.", "In 2024, the price of Birch is €24.", False),
    ("Birch costs €18 in 2023.", "In 2023, the price of Birch Plus is €24.", False),
    ("Birch costs €18 in 2023.", "In 2023, the price of Birch is €24 for visitors.", False),
    ("The price of Harbor South is €18.", "The price of South Harbor is €20.", False),
    ("The price of Harbor South is €18.", "Harbor South price is €20.", True),
    ("The badge price of Harbor South is €18.", "Harbor South charges a badge price of €22.", True),
    ("The badge price of Harbor South is €18.", "South Harbor charges a badge price of €22.", False),
    ("The badge price of Harbor South is €18.", "Harbor South charges a meal price of €22.", False),
])
def test_subject_order_and_qualifiers_survive_temporal_and_price_aliases(source, other, disputes):
    for statement, candidate in [(source, other), (other, source)]:
        assert bool(Observations({"x": {"quote": candidate}}).contrary(statement)) is disputes


async def test_dependency_veto_is_charged_reused_and_scoped(runner):  # noqa: F811
    item = "Slate is cheaper than Birch."
    data = ["Birch costs $64.", "Slate costs $35.", "The price of Birch is $10."]
    for repeat in (False, True):
        assert await claim_review.review(runner, *inputs(runner, item, data))
        record = runner.memory["claim_review"]
        assert record["roles"] == ["analyst", "critic", "reconciler"]
        assert record["reused"] == (record["roles"] if repeat else [])
        assert state(runner)["review_units"] == 3
    data[-1] = "The price of Birch is $64."
    assert not await claim_review.review(runner, *inputs(runner, item, data))
    assert not runner.memory["claim_review"]["reused"]
    assert state(runner)["review_units"] == 6


def test_finding_must_reference_a_real_alternative_on_a_dependent_claim():
    assignment = Review((Assertion(1, "Birch is cheaper than Slate.", ("a", "b")),
                         Assertion(2, "A new edition is available.", ("d",))),
                        (("a", "Birch costs $4."), ("b", "Slate costs $7."),
                         ("c", "Slate costs $3."), ("d", "A new edition is available.")), (), True)
    role = "reconciler"
    assert role in assignment.roles
    for number, ids in [(1, ("b",)), (1, ("x",)), (2, ("c",)), (1, ("b", "c"))]:
        with pytest.raises(ValueError):
            assignment.encode(role, [Finding(role, number, "disputed_operand", ids)])
    with pytest.raises(ValueError):
        assignment.decode(role, [[0], []])
    valid = Finding(role, 1, "disputed_operand", ("c",))
    assert assignment.decode(role, assignment.encode(role, [valid])) == [valid]


def test_simple_direct_or_threshold_comparisons_need_no_new_worker():
    observations = (("a", "Birch costs $4."), ("b", "Slate costs $7."), ("c", "Birch costs less than $7."))
    for message in [Assertion(1, "Birch costs less than $7.", ("a", "b")),
                    Assertion(1, "Birch costs $4.", ("a", "b")),
                    Assertion(1, "Birch is cheaper than Slate.", ("a",))]:
        assert "reconciler" not in Review((message,), observations, (), False).roles
    choice = Assertion(1, "Birch is cheaper than Slate.", ("a", "b"))
    assert "reconciler" not in Review((choice,), observations[:2], (), True).roles


async def test_mixed_review_scopes_messages_and_refuses_partial_admission(runner, monkeypatch):  # noqa: F811
    claims, proof, checks, rows = inputs(runner, "Birch is cheaper than Slate.",
                                         ["Birch costs £7.", "Slate costs £11.", "Ash costs £29."])
    claims.append(Claim(text="Ash is priced at £29.", evidence_ids=["c"]))
    criterion = "Claim 2: " + claims[-1].text
    checks.add(criterion)
    proof.checks.append(proof.checks[-1].model_copy(update={"criterion": criterion, "evidence_ids": ["c"]}))
    original, researcher = claim_review.reconcile_operands, claim_review.investigate
    called = []

    def bounded(dependencies, excerpts, contrary, checkpoint):
        assert dependencies == ((1, ("a", "b")),)
        assert dict(excerpts) == {"a": "Birch costs £7.", "b": "Slate costs £11."}
        with pytest.raises(TypeError):
            excerpts["c"] = "Injected"
        called.append("reconciler")
        return original(dependencies, excerpts, contrary, checkpoint)

    def ordinary(assertions, excerpts, index, checkpoint):
        assert assertions == (Assertion(2, claims[-1].text, ("c",)),)
        assert dict(excerpts) == {"c": "Ash costs £29."}
        called.append("researcher")
        return researcher(assertions, excerpts, index, checkpoint)

    monkeypatch.setattr(claim_review, "reconcile_operands", bounded)
    monkeypatch.setattr(claim_review, "investigate", ordinary)
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        task.options = {**task.options, "max_steps": 1}
    with pytest.raises(ValueError, match="budget exhausted"):
        await claim_review.review(runner, claims, proof, checks, rows)
    assert called == [] and "review_units" not in state(runner)
    with transaction() as session:
        task = session.get(AgentTask, runner.id)
        task.options = {**task.options, "max_steps": 2}
    assert not await claim_review.review(runner, claims, proof, checks, rows)
    assert sorted(called) == ["reconciler", "researcher"]
    ledger = state(runner)
    assert ledger["review_units"] == 4
    assert not any(name in json.dumps(ledger["review_ledger"]) for name in ("Ash", "Birch", "Slate"))


async def test_recovery_after_interrupted_comparison_retains_charges_and_fences_old_parent(runner, monkeypatch):  # noqa: F811
    proposal = "Birch is cheaper than Slate."
    rows = ["Birch costs $37.", "Slate costs $75.", "Slate costs $12."]
    claims, proof, _, evidence = inputs(runner, proposal, rows)
    assignment = Review((Assertion(1, proposal, ("a", "b")),), tuple(zip("abc", rows, strict=True)), (), False)
    old = Parent.bind(runner, assignment, assignment.binding(claims, proof, evidence))
    assert _transition(old, "start")[0] == 3
    _transition(old, "store", "analyst", [[]])
    with transaction() as session:
        session.get(Job, runner.id).lease_until = 0
        session.execute(update(Lease).where(Lease.token == runner.token).values(expires_at=0))
    recover_expired()
    resumed = AgentRunner(*claim())
    resumed.memory["evidence"] = runner.memory["evidence"]
    with pytest.raises(InterruptedError):
        _transition(old, "store", "reconciler", [[]])
    monkeypatch.setattr(claim_review, "analyze", lambda *_: pytest.fail("Replayed completed analyst"))
    assert await claim_review.review(resumed, *inputs(resumed, proposal, rows)) == ["disputed_operand for claim 1"]
    receipt = resumed.memory["claim_review"]
    assert receipt["disputed"] and receipt["reused"] == ["analyst"]
    assert receipt["used"] == state(resumed)["review_units"] == 5


async def test_publishing_requires_current_role_or_fresh_legacy_reconciliation(runner):  # noqa: F811
    args = inputs(runner, "Birch is cheaper than Slate.", ["Birch costs €6.", "Slate costs €8.", "Ash costs €4."])
    assert not await claim_review.review(runner, *args)
    claims, verification, _, stored = args
    for key in ("a", "b"):
        stored[key]["verification_status"] = "verified"
    result = {"claims": [claims[0].model_dump()], "verification": verification.model_dump(),
              "evidence": [dict(stored[key]) for key in ("a", "b")]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    receipt = runner.memory["claim_review"]
    receipt["roles"].remove("reconciler")
    runner.memory["review_stamp"] = digest(receipt)
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)
    runner.memory.pop("review_stamp")
    runner.memory["claim_review"] = {"version": 1, "mode": "paired", "assertions": 1,
                                     "observations": len(stored), "findings": [], "vetoes": 0}
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    stored["c"]["quote"] = "Slate costs €5."
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("selected,heading,alternative,other_heading,verdict", [
    ("Polder", "Polder Plus", "Polder Plus", "Polder Plus", "disputed_operand"),
    ("Polder Plus", "Polder Plus", "Polder", "Polder Plus", "disputed_operand"),
    ("Polder", "Polder Plus", "Polder", "Polder Plus", "disputed_operand"),
    ("Polder", "Polder Plus", "Polder", "Polder Basic", None),
    ("Polder Plus", "Polder Plus", "Polder", "Polder Basic", None),
    ("Polder Plus", "Polder Plus", "Polder Basic", "Polder Plus", None),
    ("Polder", "Polder Basic", "Polder Basic", "Polder Basic", "unsupported_detail"),
    ("Polder", "", "Polder Basic", "", "unsupported_detail"),
    ("Polder", "Polder Plus details", "Polder Basic", "", "unsupported_detail"),
    ("Polder Basic", "Polder Plus", "Polder Pro", "Polder Pro", "unsupported_detail"),
])
async def test_only_an_exact_rendered_heading_can_expand_an_operand(selected, heading, alternative, other_heading, verdict):
    evidence = [{"id": key, "extraction_method": "rendered_dom", "heading": owner, "source_title": "Polder Plus"}
                for key, owner in zip("abc", [heading, "Canal", other_heading], strict=True)]
    worker = SimpleNamespace(memory={"evidence": evidence}, research_mode=True)
    args = inputs(worker, "Polder Plus costs €10 more than Canal.",
                  [f"{selected} costs €90.", "Canal costs €80.", f"{alternative} costs €50."])
    objections = await claim_review.review(worker, *args, ["Polder Plus", "Canal"])
    assert objections == ([f"{verdict} for claim 1"] if verdict else [])


@pytest.mark.parametrize("metadata", [
    {"extraction_method": "other"},
    {"extraction_method": "rendered_dom", "table_header": "Price"},
    {"extraction_method": "rendered_dom", "table_owner": "X"},
])
async def test_short_operand_cannot_borrow_unbound_or_table_heading(metadata):
    evidence = [{"id": "a", "heading": "Bay Station", **metadata}, {"id": "b"}, {"id": "c"}]
    worker = SimpleNamespace(memory={"evidence": evidence}, research_mode=True)
    args = inputs(worker, "Bay Station costs $10 more than Mill.",
                  ["Bay costs $20.", "Mill costs $10.", "A monthly fee applies elsewhere."])
    assert await claim_review.review(worker, *args, ["Bay Station", "Mill"]) == ["unsupported_detail for claim 1"]


@pytest.mark.parametrize("previous", [6, 7, 8])
async def test_new_metric_policy_rejects_old_publication_and_recharges_completed_roles(runner, previous):  # noqa: F811
    from app.agent.coordination import VERSION

    assert VERSION >= 9
    args = inputs(runner, "Birch is cheaper than Slate.", ["Birch costs $7.", "Slate costs $11.", "Ash costs $12."])
    assert not await claim_review.review(runner, *args)
    claims, verification, _, stored = args
    for key in "ab":
        stored[key]["verification_status"] = "verified"
    result = {"claims": [claims[0].model_dump()], "verification": verification.model_dump(),
              "evidence": [dict(stored[key]) for key in "ab"]}
    runner.memory["planning"] = {"plan": {"subtasks": [{"kind": "verify", "status": "completed"}]}}
    runner.memory["completion_digest"] = claim_review.completion_digest(result)
    assert claim_review.publishable(result, runner.memory, require_receipt=True)
    runner.memory["claim_review"]["version"] = previous
    runner.memory["review_stamp"] = digest(runner.memory["claim_review"])
    assert not claim_review.publishable(result, runner.memory, require_receipt=True)
    with transaction() as session:
        job = session.get(Job, runner.id)
        ledger = {**job.execution_state["review_ledger"], "version": previous}
        job.execution_state = {**job.execution_state, "review_ledger": ledger}
    assert not await claim_review.review(runner, *args)
    assert runner.memory["claim_review"]["reused"] == []
    assert state(runner)["review_units"] == 6
    assert claim_review.publishable(result, runner.memory, require_receipt=True)


@pytest.mark.parametrize("all_cited", [True, False])
@pytest.mark.parametrize("assertion,left,right,dispute", [
    ("Current figures follow. Beacon is cheaper than Light.", "Beacon costs £11.", "Light costs £10.", True),
    ("Beacon is cheaper than Light. Prices include delivery.", "Beacon costs £11.", "Light costs £10.", True),
    ("A separate offer is advertised. Beacon is cheaper than Light. See details below.",
     "Beacon costs £8.", "Light costs £10.", False),
    ("Air is dearer than Sea. Beacon is cheaper than Light. The catalog is online.",
     "Beacon costs £11.", "Light costs £10.", True),
    ("Beacon is cheaper than Light.", "Beacon costs £11.", "Light costs £10.", True),
    ("Beacon is cheaper than Light.", "Beacon costs £11.", "Light costs £11.", True),
    ("Beacon is cheaper than Light.", "Beacon costs £11.", "Light costs £12.", False),
    ("Beacon is cheaper than Light.", "Beacon costs £11 monthly.", "Light costs £10 annually.", False),
    ("Beacon is cheaper than Light.", "Beacon costs £11 in 2012.", "Light costs £10.", False),
    ("Beacon is cheaper than Light.", "Beacon does not cost £11.", "Light costs £10.", False),
    ("Beacon is cheaper than Light.", "Beacon costs £11 for families.", "Light costs £10.", False),
    ("Beacon costs 50% less than Light.", "Beacon costs £20.", "Light costs £30.", True),
    ("Beacon costs 50% less than Light.", "Beacon costs £20.", "Light costs £40.", False),
    ("Beacon weighs 2 kg more than Light.", "Beacon weighs 4 kg.", "Light weighs 2500 g.", True),
    ("Beacon weighs 2 kg more than Light.", "Beacon weighs 4 kg.", "Light weighs 2000 g.", False),
])
async def test_literal_comparison_can_be_disproved_by_two_measured_sources(assertion, left, right, dispute, all_cited):
    worker = SimpleNamespace(memory={"evidence": [{"id": k} for k in "abc"]}, research_mode=True)
    args = inputs(worker, assertion, (assertion, left, right))
    refs = list("abc") if all_cited else ["a"]
    args[0][0].evidence_ids = refs
    for check in args[1].checks:
        check.evidence_ids = refs
    assert bool(await claim_review.review(worker, *args)) is dispute
    if dispute:
        assert worker.memory["claim_review"]["disputed"]
        assert worker.memory["claim_review"]["findings"][0]["evidence"] == ("b", "c")
    observed = {k: {**v, "source_id": k, "kind": "quote"} for k, v in args[3].items()}
    sources = {k: {"url": f"https://{k}.invalid/", "independence_group": k} for k in observed}
    result, graph, count, _ = reconcile([{"kind": "fact", "text": assertion, "evidence": refs}], observed, sources)
    assert count == int(dispute)
    assert any(c["kind"] == "fact" for c in result) is not dispute
    if dispute:
        assert graph["conflicts"] == [{"evidence": ["a", "b", "c"], "reason": "different_value"}]
