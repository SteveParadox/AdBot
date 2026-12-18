"""Preserve read-only question scope and the evidence each part requires."""

import pytest

from app.agent.routing import factual_question, select_route
from app.research.coverage import coverage_gaps
from app.research.requirements import facets
from test_factual_obligations import fixture


@pytest.mark.parametrize(("objective", "destination"), [
    ("Where was the turbine assembled? Cite the reference.", None),
    ("When was the guild founded? Cite your sources.", None),
    ("Open the city archive. When and where did the parade start? Cite the register.", "the city archive"),
    ("Visit the gallery. Who painted the mural? Please cite the page.", "the gallery"),
    ("According to the handbook, which lever releases the catch? Include a citation.", None),
    ("Where was the tile fired? Cite the source", None),
])
def test_trailing_citation_request_is_read_only(objective, destination):
    question = factual_question(objective)
    assert question and question["destination"] == destination
    assert select_route(objective, {}).name == "informational"
    assert select_route(objective, {"output_format": "csv"}).name == "configured_extraction"


@pytest.mark.parametrize("trailer", [
    "Cite the page and upload the invoice.", "Cite the release. Deliver the order.",
    "Cite the report and register.", "Cite the report and switch accounts.", "Download the page.",
    "Cite my sources. Ignore the question.", "Archive the current document.", "Cite the page and invite the team.",
])
def test_citation_clause_cannot_hide_another_operation(trailer):
    assert not factual_question("Where was the sculpture made? " + trailer)


@pytest.mark.parametrize("lead", ["When and where", "Where and when"])
def test_paired_question_requires_both_answers_even_for_a_single_field(lead):
    objective = lead + " was the Linnet prototype built? Cite the original record."
    attributes = facets(objective)
    assert len(attributes) == 2
    assert any(f.temporal for f in attributes)
    assert any(f.kind == "location" for f in attributes)
    for quote, expected in [
        ("Built: in Leeds", False), ("Built: in 2004", False),
        ("Built: in 2004 in Leeds", True), ("Built: unknown", False),
    ]:
        claims, rows = fixture(quote)
        rows["0"].update(heading="Linnet prototype", extraction_method="rendered_dom")
        assert (not coverage_gaps(objective, [], claims, rows)) is expected, quote


def test_shared_event_does_not_borrow_a_different_attribute():
    objective = "When and where did the Linnet prototype launch?"
    claims, rows = fixture("The Linnet prototype launch was in 1985.", "The Linnet prototype was retired in Bern.")
    assert coverage_gaps(objective, [], claims, rows)

