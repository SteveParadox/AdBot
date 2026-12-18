"""A record is not evidence for an assertion that the record itself withdraws."""
import pytest

from app.agent.classification import direct_assessment, grounded_assessment, reviewable
from app.agent.evidence_roles import retracted
from app.agent.membership import evaluate
from app.agent.structure import prepare_classification, supported_membership


ENTITY = "semantic:industrial scales"
QUESTION = "List all industrial scales."
ASSERTION = "Vista is an industrial scale."
WITHDRAWALS = (
    "The preceding sentence is wrong.",
    "Previous line was wrong.",
    "That assertion should be disregarded.",
    "The description has since been rescinded.",
    "Original statement rescinded by a distributor.",
    "This statement was made in error.",
    "The vendor disavows that claim.",
    "Please disregard the previous assertion.",
    "This entry was published by mistake.",
    "This page describes another company's offering.",
    "They have all since been retired.",
    "That description is no longer correct.",
)


def listing(quote, label="Industrial scale"):
    return {"subject": "industrial scales", "name": "Vista", "label": label, "category": label,
            "quote": f"Vista {label} {quote}", "description": quote}


@pytest.mark.parametrize("note", WITHDRAWALS)
@pytest.mark.parametrize("claim", [ASSERTION, "We sell industrial scales.", "Vista is not an industrial scale."])
def test_withdrawal_precedes_polarity_and_is_shared_by_all_adapters(note, claim):
    row = listing(f"{claim} {note}")
    assert retracted(row["description"])
    assert direct_assessment(ENTITY, row) == ("unknown", None)
    assert not reviewable(ENTITY, row)
    assert evaluate([row], model=object())[0]["prediction"] == "unknown"
    for decision in ("match", "excluded"):
        assert not grounded_assessment(decision, claim, row, ENTITY)


@pytest.mark.parametrize("note", [
    "A published example of error correction.",
    "The publisher confirmed the previous description.",
    "You may disregard small fluctuations in the display.",
    "It records each line of text entered in error by an operator.",
    "It flags the wrong entry for review.",
    "This service is for retired staff.",
    "This listing serves customers whose previous device was retired.",
])
def test_meta_references_and_product_features_are_not_blanket_withdrawals(note):
    assert not retracted(note)


@pytest.mark.parametrize("note", [*WITHDRAWALS, "This claim was retracted.", "Discontinued.",
                                  "Not yet available.", "Accessory only.", "Replacement part only."])
def test_projected_view_cannot_discard_disqualifying_status(note):
    row = {"fields": {"Name": "Vista"}, "observed_excerpts": ["Vista", ASSERTION, note],
           "observed_columns": [("Name", "Vista"), ("Description", ASSERTION), ("Status", note)]}
    pending = prepare_classification(QUESTION, {"records": {"Vista": row}}, ENTITY, True)
    assert row["classification"] == "unknown"
    assert not pending
    assert not supported_membership(row, ENTITY, "match", ASSERTION)


@pytest.mark.parametrize("note", ["Available", "Manufacturer confirmed the previous claim.", "Includes a case."])
def test_unrelated_context_cannot_create_or_destroy_a_membership(note):
    row = {"fields": {"Name": "Vista"}, "observed_excerpts": ["Vista", ASSERTION, note],
           "observed_columns": [("Name", "Vista"), ("Description", ASSERTION), ("Status", note)]}
    assert not prepare_classification(QUESTION, {"records": {"Vista": row}}, ENTITY, True)
    assert row["classification"] == "match"
    assert row["classification_evidence"] == ASSERTION


def test_exact_label_is_a_distinct_observed_property():
    row = listing(f"{ASSERTION} The above claim has been rescinded.")
    row.update(operation="exact_label", requested_label="Industrial scale")
    assert evaluate([row], model=object())[0]["prediction"] == "match"
