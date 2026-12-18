"""The literal objective and its additional criteria both constrain a listing."""

from copy import deepcopy

import pytest

from app.agent.structure import capture_digest, classification_key, retained_partial, unfiltered_partial_rows
from test_structured_categories import URL, decision, fallback, finish
from test_structured_categories import simulated_generation  # noqa: F401
from test_structured_grounding import vote


pytestmark = pytest.mark.usefixtures("simulated_generation")
GOAL = "List all garden carts."
MEMBER = "This is a garden cart."


def listing(goal=GOAL, *, criteria=(), description=MEMBER, extra=(), heading="Equipment", total="2 items"):
    runner = fallback()
    runner.memory.pop("structured_capture")
    runner.memory.update(planning={}, evidence=[], execution_route={"name": "general"})
    runner.objective = goal
    runner.options = {"success_criteria": list(criteria) or [goal]}
    runner.verification_criteria = lambda: runner.options["success_criteria"]
    group = runner.controller.observer.structural_groups[1]
    group.update(label=heading, kind="row", context=[total])
    for row in group["records"]:
        row["segments"][1:] = [{"label": label, "value": value} for label, value in
                               (("Description", description), ("Price", "GBP 23.50"), *extra)]
    action = decision("CAPTURE_RECORDS", capture={
        "group": 1, "identity": 1, "total_quote": total, "restrict_to_objective": False,
        "fields": [{"name": "Item", "position": 1}, {"name": "Price", "position": 3}],
    })
    runner.capture_records(action, {"url": URL, "record_groups": [{"id": 1}]}, runner.controller, 1)
    runner.memory.pop("planning")
    return vote(runner)


@pytest.mark.parametrize("suffix", ["and wheelbarrows", "or wheelbarrows", ", limit 1", "on this website"])
def test_unparsed_inventory_cannot_degrade_to_an_unfiltered_table(suffix):
    with pytest.raises(ValueError, match="subject or condition"):
        listing("List all garden carts " + suffix + ".", description="This is a coffee mug.")


@pytest.mark.parametrize(("goal","description"), [
    ("List editing and publishing tools.", "Edit content and publish articles in one place."),
    ("List planning and dispatch tools.", "Plan routes and dispatch local vehicles."),
    ("List research and analysis products.", "Research use and perform financial analysis."),
])
async def test_two_modifiers_share_one_record_type_but_need_both_functions(goal, description):
    proposal = listing(goal, description=description)
    result = await finish(proposal)
    assert len(result["structured_records"]) == 2
    assert all(row["classification_evidence"] == description for row in result["structured_records"])


@pytest.mark.parametrize("description", [
    "Edit content for a variety of channels.",
    "Publish articles and newsletters on demand.",
    "Edit articles but do not publish them.",
])
async def test_two_matching_reviews_cannot_remove_the_other_modifier(description):
    proposal = listing("List editing and publishing tools.", description=description)
    with pytest.raises(ValueError):
        await finish(proposal)


@pytest.mark.parametrize("lead", ["Show", "Give me", "Provide", "Identify", "Could you show"])
async def test_general_route_preserves_explicit_projection_on_unknown_compound_subject(lead):
    goal = f"{lead} garden carts and wheelbarrows."
    criteria = ["Return Item and Price."]
    control = listing(f"{lead} garden carts.", criteria=criteria)
    assert len((await finish(control))["structured_records"]) == 2
    with pytest.raises(ValueError, match="subject or condition"):
        listing(goal, criteria=criteria, description="This is a coffee mug.")
    runner = vote(fallback())
    runner.objective = goal
    runner.options = {"success_criteria": criteria}
    runner.memory.pop("structured_capture")
    with pytest.raises(ValueError, match="coverage"):
        await finish(runner)
    runner.ask_model.assert_not_awaited()


@pytest.mark.parametrize("criteria", [
    ["Do not change the site.", "Return Item and Price."],
    ["Return Item and Price.", "Do not change the site."],
    ["Find 100 unrelated entries."],
])
async def test_an_unresolved_clause_cannot_erase_other_record_requirements(criteria):
    runner = vote(fallback())
    runner.objective = "Provide garden carts."
    runner.options = {"success_criteria": criteria}
    runner.memory.pop("structured_capture")
    with pytest.raises(ValueError, match="coverage"):
        await finish(runner)
    runner.ask_model.assert_not_awaited()


@pytest.mark.parametrize("criteria", [True, False])
async def test_omitted_projection_must_be_bound_to_a_real_column(criteria):
    instruction = "Return Item and Warranty."
    kwargs = {"criteria": [instruction]} if criteria else {"goal": GOAL + " " + instruction}
    with pytest.raises(ValueError, match="observed columns"):
        listing(**kwargs)
    runner = listing(**kwargs, extra=[("Warranty", "2 years")])
    result = await finish(runner)
    assert result["structured_records"][0]["fields"] == {"Item": "Channel", "Warranty": "2 years"}


@pytest.mark.parametrize("requirement, expected", [
    ("Only include records priced below GBP 24.", True),
    ("Only include records priced below GBP 20.", False),
    ("List only items located in Derby.", True),
    ("List only items located in London.", False),
    ("Find at least 2 garden carts.", True),
    ("Find at least 100 garden carts.", False),
])
async def test_additional_success_criteria_are_checked_even_when_the_verifier_agrees(requirement, expected):
    runner = listing(criteria=["Return Item and Price.", requirement], description=MEMBER + " Located in Derby.")
    if expected:
        assert len((await finish(runner))["structured_records"]) == 2
    else:
        with pytest.raises(ValueError, match="qualifying|classified|inventory count"):
            await finish(runner)


@pytest.mark.parametrize("predicate, expected", [
    ("priced at GBP 23.50", True), ("which are priced at GBP 25", False),
    ("from 2020", True), ("from 2021", False),
])
async def test_relative_conditions_preserve_the_original_subject(predicate, expected):
    goal = f"List all garden carts {predicate}."
    runner = listing(goal, description=MEMBER + " Built in 2020.")
    if expected:
        assert len((await finish(runner))["structured_records"]) == 2
    else:
        with pytest.raises(ValueError, match="qualifying|classified"):
            await finish(runner)
    wrong = listing(goal, description="This is a coffee mug. Built in 2020.")
    with pytest.raises(ValueError, match="qualifying|classified"):
        await finish(wrong)


async def test_retained_partial_rechecks_every_explicit_predicate_and_field():
    runner = listing(description=MEMBER + " Located in Derby.")
    result = await finish(runner)
    evidence = runner.memory["evidence"]
    partial = {"source_generation": runner.memory["structured_capture"]["source_generation"], "partial": True,
               "structured_records": result["structured_records"], "evidence": evidence}
    partial["capture_digest"] = capture_digest(GOAL, partial, evidence)
    both = ["Only include items priced below GBP 24.", "List only records located in Derby."]
    assert retained_partial(partial, GOAL, None, evidence, criteria=both)
    for wrong in ("Return Item and Warranty.", "Only list records located in Bath.", "Only include items under GBP 20."):
        assert not retained_partial(partial, GOAL, None, evidence, criteria=[*both, wrong])


async def test_explicit_collection_source_is_bound_independently_of_its_filter():
    goal = "List all entries for Equipment under GBP 24 with Item and Price."
    with pytest.raises(ValueError, match="requested source"):
        listing(goal, heading="Unrelated")
    runner = listing(goal)
    result = await finish(runner)
    assert [row["fields"]["Item"] for row in result["structured_records"]] == ["Channel", "Icepack"]
    assert [call.args[0] for call in runner.ask_model.await_args_list] == ["verify"]


@pytest.mark.parametrize("criteria, expected", [(["Return Item."], 2), (["Return Item and Weight."], 0)])
async def test_worker_failure_rechecks_raw_partial_projection(client, target, monkeypatch, criteria, expected):
    from app.agent.runner import AgentRunner
    from app.config import settings
    from app.db import AgentTask, transaction
    from app.jobs import claim
    from app.worker import execute

    goal = "Extract all rows from the table."
    interrupted = fallback(goal)
    capture = interrupted.memory["structured_capture"]
    assert len(unfiltered_partial_rows(goal, criteria, {}, capture)) == expected

    async def stop(self):
        with transaction() as session:
            task = session.get(AgentTask, self.id)
            task.memory = {**task.memory, **interrupted.memory}
        raise RuntimeError("Stopped after a structural observation")

    monkeypatch.setattr(AgentRunner, "run", stop)
    # An explicit additional criterion uses the model-assisted route. The
    # interrupted runner above replaces execution before any provider call.
    monkeypatch.setattr(settings(), "ai_provider", "local")
    created = client.post("/api/agent/tasks", json={"website_id": target["id"], "objective": goal,
                                                     "success_criteria": criteria})
    assert created.status_code == 201
    job = created.json()["id"]
    await execute(*claim())
    result = client.get(f"/api/agent/tasks/{job}").json()
    assert result["status"] == "failed" and result["result"]["partial"]
    assert len(result["result"]["structured_records"]) == expected


@pytest.mark.parametrize("heading,total,description,expected", [
    ("Products", "2 products", MEMBER, True), ("Equipment", "2 products", MEMBER, False),
    ("Products", "2 rows", MEMBER, False), ("Products", "2 products", "This is not a product.", False),
    ("Products", "2 products", "This is a review of the latest products.", False),
])
async def test_bare_role_requires_a_declared_inventory_and_uncontested_record(heading, total, description, expected):
    runner = listing("List all products.", heading=heading, total=total, description=description,
                     criteria=["Include the prices."])
    if expected:
        result = await finish(runner)
        assert all(row["fields"] == {"Item": row["identity"], "Price": "GBP 23.50"}
                   and row["classification_evidence"] == total
                   for row in result["structured_records"])
    else:
        with pytest.raises(ValueError, match="qualifying|classified"):
            await finish(runner)


@pytest.mark.parametrize("mode,field,wrong", [("tagged", "Tags", "Category"), ("labeled", "Category", "Tags")])
@pytest.mark.parametrize("suffix", ["with Item and Price", "under GBP 24 with Item and Price"])
async def test_literal_modes_survive_projection_filter_and_recovery(mode, field, wrong, suffix):
    goal = f"List all entries {mode} Spring {suffix}."
    for column, value in ((wrong, "Spring"), (field, "Spring catalog")):
        runner = listing(goal, extra=[(column, value)])
        with pytest.raises(ValueError, match="qualifying|classified"):
            await finish(runner)
        runner.ask_model.assert_not_awaited()
    runner = listing(goal, extra=[(field, "SPRING")])
    result = await finish(runner)
    assert [call.args[0] for call in runner.ask_model.await_args_list] == ["verify"]
    assert all(row["classification_evidence"] == "SPRING" for row in result["structured_records"])
    row = deepcopy(result["structured_records"][0])
    evidence = runner.memory["evidence"]
    partial = {"source_generation": runner.memory["structured_capture"]["source_generation"], "partial": True,
               "structured_records": [row], "evidence": evidence}
    partial["capture_digest"] = capture_digest(goal, partial, evidence)
    assert retained_partial(partial, goal, None, evidence)
    row["classification_evidence"] = MEMBER
    row["classification_key"] = classification_key(goal, row)
    partial["capture_digest"] = capture_digest(goal, partial, evidence)
    assert not retained_partial(partial, goal, None, evidence)


@pytest.mark.parametrize("goal", [GOAL, "Find 100 garden carts.", "List garden carts."])
async def test_an_extra_criterion_cannot_make_a_single_excerpt_sufficient_for_a_listing(goal):
    runner = vote(fallback(goal))
    runner.memory.pop("structured_capture")
    runner.options = {"success_criteria": ["Do not change any site data."]}
    with pytest.raises(ValueError, match="coverage"):
        await finish(runner)
    runner.ask_model.assert_not_awaited()


@pytest.mark.parametrize(("goal", "observation"), [
    ("List buying and tracking services.", "Buyers track shipments and purchase new stock in one place."),
    ("List training and assessment facilities.", "Trainers assess progress and educate apprentices in a workshop."),
    ("List analysis and reporting tools.", "Analysts report trends and examine original documents."),
    ("List editing and translation platforms.", "Editors translate documents and redact private names."),
])
async def test_coordinated_activity_requires_an_actor_and_its_own_predicate(goal, observation):
    result = await finish(listing(goal, description=observation))
    assert len(result["structured_records"]) == 2
    assert all(row["classification_evidence"] == observation for row in result["structured_records"])


@pytest.mark.parametrize("description", [
    "Track shipments and purchase equipment in one place.",
    "Buyers track shipments and download information.",
    "Suppliers track shipments and manage purchase documents for buyers.",
    "Buyers track shipments and never purchase equipment.",
    "Buyers track shipments and sellers purchase equipment.",
    "Buyers track car parts. Staff purchase new stock.",
    "Buyers track car parts and might purchase other vehicles.",
    "Buyers track documents and purchase receipts are archived.",
])
async def test_an_occupation_or_a_possible_activity_cannot_cover_an_omitted_modifier(description):
    with pytest.raises(ValueError):
        await finish(listing("List buying and tracking services.", description=description))


def test_action_index_does_not_trust_altered_or_absent_files(monkeypatch, tmp_path):
    from app.agent import lexicon

    quote = "Analysts report trends and examine original documents."
    assert lexicon.related_activity(["analysis"], quote)
    lexicon._index.cache_clear()
    try:
        monkeypatch.setattr(lexicon, "__file__", str(tmp_path / "__init__.py"))
        assert not lexicon.related_activity(["analysis"], quote)
        (tmp_path / "actions-v1.json").write_bytes(b"0" * lexicon._SIZE)
        lexicon._index.cache_clear()
        assert not lexicon.related_activity(["analysis"], quote)
    finally:
        lexicon._index.cache_clear()
