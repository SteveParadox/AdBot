"""Ordinary listings retain the same record conditions as exhaustive ones."""

from copy import deepcopy

import pytest

from app.agent.capture_review import (inventory_size_met, observed_subject, scope_verdict,
                                      scoped_condition)
from app.agent.discovery import automatic_capture
from app.agent.structure import capture_digest, classification_key, retained_partial
from test_structured_categories import URL, finish
from test_structured_grounding import capture, vote


SUBJECT = "garden carts"
DESCRIPTION = "This product is a garden cart."


def observed_group():
    return {"id": 1, "kind": "row", "label": "Equipment", "observed_count": 2, "truncated": False,
            "records": [{"segments": [{"label": "Item", "value": name},
                                      {"label": "Description", "value": DESCRIPTION},
                                      {"label": "Price", "value": "GBP 23.50"}]}
                        for name in ("Ivy", "Holly")]}


@pytest.mark.parametrize("fields, projected", [
    ("Item and Price", [("Item", 1), ("Price", 3)]),
    ("Price, Item and Description", [("Price", 3), ("Item", 1), ("Description", 2)]),
    ("Item and Warranty", None),
])
def test_automatic_capture_respects_requested_fields(fields, projected):
    group = observed_group()
    observation = {"url": URL, "record_groups": [{"id": 1}]}
    result = automatic_capture(observation, {1: group}, f"List {SUBJECT} with {fields}.")
    if projected is None:
        assert result is None
    else:
        assert [(field.name, field.position) for field in result.capture.fields] == projected


async def test_explicit_projection_recovers_unambiguous_omissions_before_mapping_every_row():
    runner = vote(capture([("Description", DESCRIPTION), ("Price", "GBP 23.50")],
                          objective=f"List all {SUBJECT} with Item and Description.",
                          projection=[("Item", 1), ("Price", 3)]))
    result = await finish(runner)
    assert [row["fields"] for row in result["structured_records"]] == [
        {"Item": "Channel", "Description": DESCRIPTION}, {"Item": "Icepack", "Description": DESCRIPTION},
    ]


@pytest.mark.parametrize("prefix", ["List", "List all"])
@pytest.mark.parametrize("scope, extra, expected", [
    ("in Nantes", "Located in Nantes.", True),
    ("in Nantes", "Located in Paris.", False),
    ("without batteries", "No batteries.", True),
    ("without batteries", "Includes batteries.", False),
    ("excluding refurbished", "This item is refurbished.", False),
    ("under £24", "Unit price £23.50.", True),
    ("under £23.50", "Unit price £23.50.", False),
    ("under £23", "The current price is £23.50.", False),
    ("after 2022", "Built in 2024.", True),
    ("after 2022", "Built in 1998.", False),
    ("after 2022", "Copyright 2024.", False),
    ("under 10 kg", "Unit price £23.50.", False),
    ("between 2020 and 2022", "Published in 2021.", False),
])
async def test_category_and_filter_are_independently_required(prefix, scope, extra, expected):
    objective = f"{prefix} {SUBJECT} {scope}."
    assert observed_subject(objective) == "semantic:" + SUBJECT
    runner = vote(capture([("Description", f"{DESCRIPTION} {extra}"), ("Price", "GBP 23.50")],
                          objective=objective, enumeration=prefix == "List"))
    if expected:
        result = await finish(runner)
        assert len(result["structured_records"]) == 2
        assert [call.args[0] for call in runner.ask_model.await_args_list] == ["verify"]
    else:
        with pytest.raises(ValueError, match="could not be classified|no qualifying"):
            await finish(runner)
        runner.ask_model.assert_not_awaited()


@pytest.mark.parametrize("scope, columns, expected", [
    ("before 2022", [("Year", "2022")], "excluded"),
    ("before 2022", [("Year", "2021")], "match"),
    ("after 2020", [("Description", "Released on 2024-02-29.")], "match"),
    ("after 2020", [("Description", "Released on 2023-02-29.")], "unknown"),
    ("after 2020", [("Year", "2024"), ("Description", "Manufactured in 2001.")], "unknown"),
    ("after 2020", [("Year", "2024"), ("Notes", "Not released in 2024.")], "unknown"),
    ("under $50", [("Price", "USD 25"), ("Description", "Unit price $25.")], "match"),
    ("under $50", [("Price", "USD 25"), ("Description", "Unit price $35.")], "unknown"),
    ("under $50", [("Price", "USD 25"), ("Details", "New price USD 75.")], "unknown"),
    ("under $50", [("Price", "EUR 25")], "unknown"),
    ("under $50", [("Price", "$25")], "unknown"),
    ("under $50", [("Price", "USD 25–40")], "unknown"),
    ("under $50", [("Price", "USD 25 per month")], "unknown"),
    ("under $50", [("Price", "USD 25" + " " * 110 + "per month")], "unknown"),
    ("at most £23.50", [("Price", "GBP 23.50")], "match"),
    ("over EUR 24", [("Price", "£25")], "unknown"),
    ("in Nantes", [("Location", "Nantes"), ("Description", "This is not located in Nantes.")], "unknown"),
    ("in Nantes", [("Title", "Located in Nantes.")], "unknown"),
    ("in Nantes", [("Location", "Nantes"), ("Notes", "Located in Paris.")], "unknown"),
])
def test_comparisons_need_a_complete_uncontested_declaration(scope, columns, expected):
    condition = scoped_condition(f"List {SUBJECT} {scope}.")
    verdict, evidence = scope_verdict(condition, {"observed_columns": columns})
    assert verdict == expected
    if verdict != "unknown":
        assert evidence in {value for _, value in columns}


@pytest.mark.parametrize("scope", ["under £24 with Item and Price", "with Item and Price under £24"])
async def test_recovered_facts_must_still_satisfy_requested_fields_and_predicates(scope):
    objective = f"List {SUBJECT} {scope}."
    runner = vote(capture([("Description", DESCRIPTION), ("Price", "GBP 23.50")], objective=objective,
                          enumeration=True, projection=[("Item", 1), ("Price", 3)]))
    result = await finish(runner)
    row = deepcopy(result["structured_records"][0])
    evidence = runner.memory["evidence"]
    partial = {"source_generation": runner.memory["structured_capture"]["source_generation"], "partial": True,
               "structured_records": [row], "evidence": evidence}
    partial["capture_digest"] = capture_digest(objective, partial, evidence)
    assert retained_partial(partial, objective, None, evidence)
    row["fields"].pop("Price")
    # A previously accepted projection cannot survive on a historical vote alone.
    row["classification_key"] = classification_key(objective, row)
    partial["capture_digest"] = capture_digest(objective, partial, evidence)
    assert retained_partial(partial, objective, None, evidence) is None


@pytest.mark.parametrize("count, expected", [
    ("2", True), ("3", False), ("1", False), ("at least 2", True), ("at least 100", False),
    ("at most 1", False), ("exactly 1", False), ("the first 1", False),
    ("between 1 and 4", True), ("between 3 and 5", False),
])
async def test_inventory_size_checks_use_the_qualified_rows_after_verification(count, expected):
    runner = vote(capture([("Description", DESCRIPTION)], objective=f"List {count} {SUBJECT}.", enumeration=True))
    if expected:
        result = await finish(runner)
        assert len(result["structured_records"]) == 2
    else:
        with pytest.raises(ValueError, match="inventory count"):
            await finish(runner)
        assert runner.memory["research_partial"]["verification"]["complete"] is False


def test_duplicate_or_excluded_records_cannot_satisfy_a_minimum():
    records = {"first": {"identity": "Maple"}, "second": {"identity": "  MAPLE "},
               "third": {"identity": "Elm", "classification": "excluded"}}
    assert not inventory_size_met("List at least 2 carts.", records)
