"""The same runner limits reading, interpretation and final verification."""

from __future__ import annotations

from test_adaptive_inventory import fixture_server, observed_site, run, stored  # noqa: F401

import pytest


@pytest.mark.browser
async def test_policy_reaches_real_worker_and_reserves_verification(client, target, observed_site):  # noqa: F811
    result = await run(client, target, limit=4)
    assert result["status"] == "completed", result.get("error")
    memory, steps = stored(result["id"])
    assert len(steps) == 3
    assert result["model_calls"] == 0
    assert memory["adaptive_budget"]["max_steps"] == 4
    route = result["reasoning"]
    assert route["policy"] == "adaptive"
    assert route["visited"] == len(steps)
    assert route["verified"] and route["model_calls"] == 0
    assert route["decisions"] >= 3 and route["cache_hits"] >= 1
    assert route["highest_level"] >= 3
    assert route["policy_revision"]
    assert route["remaining_steps"] == 1
    assert route["remaining_pages"] >= 0
    assert memory["reasoning"]["policy_revision"] == route["policy_revision"]


@pytest.mark.browser
async def test_missing_provider_keeps_verified_work_and_explicit_open_gaps(client, target, observed_site):  # noqa: F811
    pages, visits = observed_site
    pages["/fiber"] = "<main><h1>Angle</h1><p>Details are pending.</p></main>"
    result = await run(client, target, limit=3)
    assert result["model_calls"] == 0
    memory, _ = stored(result["id"])
    assert any(r["classification"] == "unknown" for r in memory["directory"]["records"].values())
    assert result["status"] != "completed"
    assert "model_unavailable" in result["reasoning"]["limitations"]
    assert result["reasoning"]["unresolved"] > 0
    assert len(visits) == len(set(visits))


@pytest.mark.parametrize(
    ("objective", "op"),
    [
        ("Find rings with a top, or with an edge.", "any"),
        ("Find rings that roll, or that glow.", "any"),
        ("Find rings with a rope, and a shell.", "all"),
        ("Find rings with (a hook, or a rope) and a shell.", "any"),
        ("Find rings with no ties, or with quick fasteners.", "any"),
    ],
)
def test_separator_qualifies_the_connector_not_the_argument(objective, op):
    from app.agent.adaptive.requirements import compile_request

    spec = compile_request(objective)
    assert not spec.clarification
    if op == "all":
        root = spec.nodes[spec.root]
        assert root.op == op and [spec.nodes[i].text for i in root.children] == ["rings", "a rope", "a shell"]
    else:
        assert any(n.op == op and len(n.children) == 2 for n in spec.nodes)
    assert not any(n.text.endswith(",") for n in spec.nodes if n.predicate)
    assert all(objective[n.start : n.end] == n.text for n in spec.nodes)


@pytest.mark.parametrize(
    "request_text",
    [
        "Find rings with a hook, or.",
        "Find rings with a hook, and, or.",
        "Find rings with a hook, or or a cord.",
        "Find rings with a hook, or, or a cord.",
    ],
)
def test_separator_never_invents_missing_logical_operands(request_text):
    from app.agent.adaptive.requirements import compile_request

    try:
        evaluator = compile_request(request_text)
    except ValueError:
        return
    assert evaluator.clarification


@pytest.mark.parametrize(
    ("objective", "text", "level"),
    [
        ("Find rings.", "This is a ring.", 1),
        ("Find rings with a hook.", "This ring has a hook.", 2),
        ("Find rings with a hook.", "This is a ring.", 3),
        ("Find rings with no hook.", "This ring has a hook.", 4),
        ("Find rings with a hook or a band.", "This ring has a band.", 4),
        ("Find rings weighing at least 100 g.", "This ring weighs 1 kg.", 4),
    ],
)
def test_adaptive_depth_and_consequence_are_independent(objective, text, level):
    from app.agent.adaptive.reasoning import resolve, validated
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.evidence import Passage

    spec = compile_request(objective)
    facts = [Passage(subject="Arc", source="a", text=text)]
    result = resolve(spec, "Arc", facts, now=0)
    assert result.level == level
    assert result.critical is (level >= 3)
    assert result.counterfactual is (level >= 4)
    assert validated(spec, "Arc", facts, result, now=0)
    important = resolve(spec, "Arc", facts, now=0, consequential=True)
    assert important.level == 5
    assert important.critical and important.authorization_required
    assert important.decision.status == result.decision.status
    assert not validated(spec, "Arc", facts, result, now=0, consequential=True)
    assert not validated(spec, "Arc", facts, important, now=0)
    assert not validated(spec, "Arc", [], important, now=0, consequential=True)


@pytest.mark.parametrize(
    "target,phrase,proof",
    [
        ("circuits", "detect surges and interrupt their current", "This circuit detects surges."),
        ("groups", "review records and submit their conclusions", "This group reviews records."),
        ("authors", "borrow tools and keep their notes", "This author borrows tools."),
        ("birds", "dig and shelter their own young", "This bird digs."),
    ],
)
def test_possessive_arguments_of_a_relative_predicate_do_not_become_output_columns(target, phrase, proof):
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.evidence import Passage

    s = compile_request("List all " + target + " that " + phrase + ".")
    assert not s.roles()["fields"]
    assert phrase.split(" and ")[1] in s.roles()["mandatory"]
    r = resolve(s, "Nim", [Passage(subject="Nim", text=proof, source="a")], now=0)
    assert r.decision.status != "supported"


@pytest.mark.parametrize("opening", ["I only want", "We only need", "I want only", "We need only"])
def test_focus_particles_do_not_consume_the_target_or_imply_an_action(opening):
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.read_scope import listing_request
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.evidence import Passage

    s = compile_request(opening + " instruments with a dial.")
    assert s.target == "instruments"
    assert not listing_request(s)
    r = resolve(s, "Arc", [Passage(subject="Arc", source="a", text="This instrument has a dial.")], now=0)
    assert r.decision.status == "supported"


@pytest.mark.parametrize(
    "text",
    [
        "I only deleted instruments with a dial.",
        "We only bought instruments.",
        "I only want to send instruments.",
        "We only need to change instruments.",
        "I only want you to issue receipts.",
    ],
)
def test_focus_does_not_change_the_read_only_contract(text):
    from app.agent.adaptive.requirements import compile_request
    from app.agent.adaptive.read_scope import listing_request, restriction

    s = compile_request(text)
    assert listing_request(s) or restriction([text]) or s.clarification


@pytest.mark.parametrize(
    "statement",
    [
        "This ring has a hook.",
        "This ring has an attachment.",
        "This ring has a hook. Unknown.",
        "It has loops.",
        "The hook belongs to a different ring.",
    ],
)
def test_fallback_to_a_second_reading_does_not_invoke_the_first_reader_twice(statement, monkeypatch):
    from app.agent.adaptive.evidence import Assessment, Passage
    from app.agent.adaptive.reasoning import resolve
    from app.agent.adaptive.requirements import compile_request

    original = Assessment.read
    spec = compile_request("Find rings with a hook.")
    first = Assessment(spec, "Cinnabar")
    starts = []

    def count(self, *args, **kwargs):
        if self is first:
            starts.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Assessment, "read", count)
    r = resolve(spec, "Cinnabar", [Passage(subject="Cinnabar", text=statement, source="page")], reader=first, now=1)
    assert r.level >= 2 and starts == [1]
