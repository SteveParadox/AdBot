"""Paired votes never replace record-level evidence or a faithful projection."""

from unittest.mock import AsyncMock

import pytest

from app.agent import offline_collection
from app.agent.structure import READ_STRUCTURE, RecordCapture, map_group
from app.config import settings
from test_collection_observation import catalog_page  # noqa: F401
from test_structured_categories import URL, decision, fallback, finish, optimistic_provider
from test_structured_categories import simulated_generation  # noqa: F401


pytestmark = pytest.mark.usefixtures("simulated_generation")
OBJECTIVE = "List all garden carts."
SUPPORTED = "This is a garden cart."


def capture(columns, *, objective=OBJECTIVE, projection=None, enumeration=False, group=None):
    runner = fallback()
    runner.objective = objective
    runner.enumeration_mode = enumeration
    runner.memory.update(planning={}, evidence=[])
    runner.memory.pop("structured_capture")
    observer = runner.controller.observer
    if group is None:
        group = observer.structural_groups[1]
        for record in group["records"]:
            record["segments"][1:] = [{"label": k, "value": v} for k, v in columns]
    observer.structural_groups = {1: group}
    action = decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "total_quote": "2 items",
        "fields": [{"name": name, "position": n} for name, n in (projection or [("Item", 1)])],
    })
    runner.capture_records(action, {"url": URL, "record_groups": [{"id": 1}]}, runner.controller, 1)
    runner.memory.pop("planning")
    return runner


def vote(runner, *, exclude=()):
    """The proposal, independently reordered reviewer and final verifier agree."""
    async def assess(kind, payload, schema, **kwargs):
        if kind == "classify":
            return schema(records=[
                {"id": row["id"], "classification": "excluded" if row["name"] in exclude else "match",
                 "evidence": 1} for row in payload["records"]
            ])
        return await optimistic_provider(kind, payload, schema, **kwargs)

    runner.ask_model = AsyncMock(side_effect=assess)
    return runner


@pytest.mark.parametrize("enumeration", [True, False])
@pytest.mark.parametrize("columns", [
    [("Description", "This is a waterproof jacket.")],
    [("Description", "This is a handbook for garden carts.")],
    [("Description", "A training video for first-time garden cart owners.")],
    [("Description", "Replacement handles for garden carts.")],
    [("Category", "Jackets"), ("Description", "This is a waterproof jacket.")],
    [("Category", "Brand new garden carts for sale")],
    [("Description", SUPPORTED + " This is a waterproof jacket.")],
    [("Description", SUPPORTED), ("Notes", "This is not a garden cart.")],
    [("Description", "This is not a garden cart."), ("Details", SUPPORTED)],
    [("Title", "Stores a garden cart component inventory.")],
    [("Status", "This is a garden cart.")],
    [("Tags", SUPPORTED)],
])
async def test_votes_cannot_override_contradictions_or_cite_non_descriptive_fields(columns, enumeration):
    runner = vote(capture(columns, enumeration=enumeration))
    with pytest.raises(ValueError, match="could not be classified|no qualifying"):
        await finish(runner)
    assert all(call.args[0] != "verify" for call in runner.ask_model.await_args_list)


@pytest.mark.parametrize("batch_size", [1, 10])
@pytest.mark.parametrize("enumeration", [True, False])
async def test_opposite_decisions_on_identical_facts_do_not_publish_or_survive_replay(monkeypatch, batch_size, enumeration):
    monkeypatch.setattr(settings(), "agent_classification_batch_rows", batch_size)
    runner = vote(capture([("Description", "Carries garden loads between the shed and the garden.")],
                          enumeration=enumeration), exclude={"Icepack"})
    for _ in range(2):
        with pytest.raises(ValueError, match="could not be classified"):
            await finish(runner)
        rows = runner.memory["structured_capture"]["records"]
        assert {row["classification"] for row in rows.values()} == {"unknown"}
        assert all("classification_evidence" not in row for row in rows.values())
    assert all(call.args[0] != "verify" for call in runner.ask_model.await_args_list)


async def test_partial_conflicting_with_new_group_is_withheld_even_if_review_is_interrupted():
    from copy import deepcopy

    from app.agent.structure import retained_partial

    disputed = "Carries garden loads between the shed and the garden."
    independent = "Transports potted plants and soil around the vegetable patch."
    runner = vote(fallback("List garden carts.", descriptions=(disputed, independent), enumeration=True))
    original = runner.ask_model

    async def incomplete(kind, payload, schema, **kwargs):
        result = await original(kind, payload, schema, **kwargs)
        if kind == "verify":
            result.complete = result.checks[0].met = False
        return result

    runner.ask_model = incomplete
    with pytest.raises(ValueError, match="verification incomplete"):
        await finish(runner)
    partial = runner.memory["research_partial"]
    assert [row["identity"] for row in partial["structured_records"]] == ["Channel", "Icepack"]

    group = runner.controller.observer.structural_groups[1]
    for row, name, purpose in zip(group["records"], ("Sun", "Moon"),
                                  (disputed, "Carries lawn tools and seeds through kitchen gardens."), strict=True):
        row["segments"][0]["value"] = name
        row["segments"][1]["value"] = purpose
    runner.memory["planning"] = {}
    runner.capture_records(decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "fields": [{"name": "Item", "position": 1}],
    }), {"url": URL, "record_groups": [{"id": 1}]}, runner.controller, 2)
    runner.memory.pop("planning")
    paired = vote(runner, exclude={"Sun"}).ask_model
    checkpoint = {}

    async def save(*_):
        checkpoint.update(deepcopy(runner.memory))

    async def accept(kind, payload, schema, **kwargs):
        result = await paired(kind, payload, schema, **kwargs)
        if kind == "verify":
            for check in result.checks:
                check.evidence_ids = ["capture-1", "capture-2"]
        return result

    runner.checkpoint, runner.ask_model = save, accept
    result = await finish(runner)
    assert [row["identity"] for row in result["structured_records"]] == ["Icepack", "Moon"]
    # The worker may stop after paired votes, before in-memory reconciliation.
    retained = retained_partial(checkpoint["research_partial"], runner.objective,
                                checkpoint["structured_capture"], checkpoint["evidence"])
    assert [row["identity"] for row in retained["structured_records"]] == ["Icepack"]


@pytest.mark.parametrize("enumeration", [True, False])
async def test_verifier_inspects_matches_and_exclusions_for_exhaustive_captures(enumeration):
    runner = vote(fallback(enumeration=enumeration), exclude={"Icepack"})
    result = await finish(runner)
    assert [row["identity"] for row in result["structured_records"]] == ["Channel"]
    reviewed = runner.ask_model.await_args_list[-1].args[1]["captured_records"]["records"]
    assert {name: row["classification"] for name, row in reviewed.items()} == {
        "Channel": "match", "Icepack": "excluded",
    }


@pytest.mark.parametrize("enumeration", [True, False])
async def test_publication_cannot_switch_an_exclusion_after_the_verifier_saw_it(enumeration):
    runner = fallback(enumeration=enumeration)

    async def change_verdict(kind, payload, schema, **kwargs):
        result = await optimistic_provider(kind, payload, schema, **kwargs)
        if kind == "verify":
            runner.memory["structured_capture"]["records"]["Icepack"]["classification"] = "match"
        return result

    runner.ask_model = change_verdict
    with pytest.raises(ValueError, match="changed during verification"):
        await finish(runner)


@pytest.mark.parametrize("control", [True, False])
async def test_requested_projection_binds_each_field_to_its_own_header(control):
    columns = [("Description", SUPPORTED), ("Price", "25 USD")]
    objective = "List all garden carts with Item and Price."
    if control:
        runner = vote(capture(columns, objective=objective, projection=[("Price", 3), ("Item", 1)]))
        result = await finish(runner)
        assert result["structured_records"][0]["fields"] == {"Price": "25 USD", "Item": "Channel"}
    else:
        with pytest.raises(ValueError, match="column|field"):
            capture(columns, objective=objective, projection=[("Price", 1), ("Item", 3)])


def test_projection_cannot_assemble_a_field_from_unrelated_header_terms():
    with pytest.raises(ValueError, match="columns"):
        capture([("Sale", "Yes"), ("Price", "25 USD")],
                objective="List all garden carts with Item and Sale Price.",
                projection=[("Item", 1), ("Sale", 2), ("Price", 3)])


@pytest.mark.parametrize("evidence", [
    [("Type", "Manual model."), ("Marketing", "No manual models on display.")],
    [("Marketing", "No manual models on display.")],
    [("Description", "There are no manual models in the showroom.")],
    [("Title", "No manual models.")],
    [("Features", "Manual model."), ("Description", "These are not manual models.")],
])
async def test_negative_scope_requires_an_uncontested_record_predicate(evidence):
    runner = vote(capture([("Description", SUPPORTED), *evidence],
                          objective="List all garden carts excluding manual models."))
    with pytest.raises(ValueError, match="could not be classified|no qualifying"):
        await finish(runner)


@pytest.mark.parametrize("identity", [2, 3])
def test_observed_identity_cannot_be_replaced_to_remove_denials(identity):
    group = {"records": [{"segments": [
        {"label": "Item", "value": "Sunbeam"}, {"label": "Description", "value": "This is not a garden cart."},
        {"label": "Tag", "value": "Gardening"}, {"label": "Details", "value": SUPPORTED},
    ]}]}
    mapping = RecordCapture(group=1, identity=identity, fields=[{"name": "Item", "position": 1}])
    with pytest.raises(ValueError, match="identity"):
        map_group(group, mapping, complete_context=True)


@pytest.mark.parametrize("header, text, admitted", [
    ("Description", "This is a waterproof jacket.", False),
    ("Purpose", "A training video for first-time garden cart owners.", False),
    ("Title", "Carries soil between garden beds on two wooden wheels.", False),
    ("Purpose", "Carries soil between garden beds on two wooden wheels.", True),
])
async def test_installed_review_requires_the_same_evidence(monkeypatch, header, text, admitted):
    async def local(_runner, _controller, items, _cfg, *, on_batch):
        on_batch([{"id": item["id"], "prediction": "match", "evidence": item["description"]} for item in items])

    monkeypatch.setattr(offline_collection, "classify_local", local)
    runner = capture([(header, text)])
    rows = list(runner.memory["structured_capture"]["records"].values())
    unresolved = await offline_collection.assess_structured(runner, rows, "semantic:garden carts", settings())
    assert unresolved == ([] if admitted else rows)
    assert all((row.get("classification") == "match") is admitted for row in rows)


@pytest.mark.browser
@pytest.mark.parametrize("individual", [False, True])
async def test_typed_wrappers_and_bare_disclaimers_reach_record_review(catalog_page, individual):  # noqa: F811
    for extra in (
        '<div><span itemprop="keywords">This is a garden cart.</span></div>',
        '<div><span itemprop="description KEYWORDS">This is a garden cart.</span></div>',
        '<div><a href="/tags/new">This is a garden cart.</a></div>',
        '<div><a href="/elsewhere" rel="nofollow TAG">This is a garden cart.</a></div>',
        '<div><span aria-label="Tags">This is a garden cart.</span></div>',
        '<p>This is a garden cart.</p>This is a waterproof jacket.',
        'This is not a garden cart.<p>This is a garden cart.</p>',
        '<div><p>This is a garden cart.</p>This is not a garden cart.</div>',
        '<p><b itemprop="keywords">This is a garden cart.</b></p>',
    ):
        records = "".join(f'<article><h2>{name}</h2>{extra}</article>' for name in ("Orchid", "Maple"))
        await catalog_page.set_content(f'<main><h1>Inventory</h1><p>2 items</p><section>{records}</section></main>')
        groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 500, "rows": 100, "individual": individual})
        group = next(g for g in groups if g["kind"] == "repeated")
        runner = vote(capture([], enumeration=individual, group=group))
        with pytest.raises(ValueError, match="could not be classified|no qualifying"):
            await finish(runner)
        assert all(call.args[0] != "verify" for call in runner.ask_model.await_args_list)


@pytest.mark.browser
@pytest.mark.parametrize("kind", ["semantic", "detail"])
async def test_heading_fallback_uses_the_same_whole_record_and_metadata(kind, catalog_page):  # noqa: F811
    heading, names = ("h2", ["Oak", "Pine"]) if kind == "semantic" else ("h1", ["Oak"])
    for body, expected in (
        ("<p>This product is a garden cart.</p>", True),
        ('<p itemprop="keywords">This product is a garden cart.</p>', False),
        ('<p><a rel="tag" href="/tag/yard">This product is a garden cart.</a></p>', False),
        ('<p>This product is a garden cart.</p><p>This product is a snow shovel.</p>', False),
        ('This is not a garden cart.<p>This product is a garden cart.</p>', False),
        ('<p>This product is a garden cart.</p>This is not a garden cart.', False),
    ):
        html = "".join(f"<{heading}>{name}</{heading}>{body}" for name in names)
        await catalog_page.set_content(f"<main>{html}</main>")
        groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 300, "rows": 100, "individual": True})
        group = next((g for g in groups if g["kind"] == kind), None)
        if group is None:
            assert not expected
            continue
        runner = vote(capture([], objective="List garden carts.", enumeration=True, group=group))
        if expected:
            result = await finish(runner)
            assert [row["identity"] for row in result["structured_records"]] == names
        else:
            with pytest.raises(ValueError, match="no qualifying"):
                await finish(runner)
