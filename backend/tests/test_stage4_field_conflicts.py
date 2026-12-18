"""Record-level warning checks for two already co-located short facts."""
import pytest

from app.research.integrity import adjacent_field_conflict


@pytest.mark.parametrize("other", [
    "Correction: use F4-701 instead of DZ-630",
    "Release note: DZ-630 was superseded",
    "Correction: GD-971",
    "Record validity: erroneous",
    "Status: withdrawn",
    "Record status: not verified",
    "Record validity: no",
    "STATUS：Wit\u200bHDRAWN",
    "Entry state: retracted",
    "Accuracy: disputed",
    "Notice: data provisional",
    "Warning: do not use the previous values",
    "Report is obsolete",
    "Record was voided",
    "Document status: pending independent review",
    "An editor replaced DZ-630 yesterday",
    "Comment: old value DZ-630 should be discarded",
    "Part number: missing",
    "Part number validity: questionable",
])
def test_adverse_status_or_corrective_language_invalidates_atomic_citation(other):
    assert adjacent_field_conflict("Part number: DZ-630", other)


@pytest.mark.parametrize("other", [
    "Revision group: SX-040", "Previous inspection: 2025-11-10", "Status: available",
    "Part number: DZ-630", "Record status: active", "Area: Eastern",
    "Guidance: user manual available", "Renewal date: 2026-01-10",
    "Corrections: none", "Replacement cost: 7 USD",
    "Related record: DZ-630", "Expired stock: 5", "Warranty: expired",
    "Secondary approval status: pending", "Link: https://records.invalid/past",
])
def test_arbitrary_qualifiers_on_another_field_do_not_veto_an_unrelated_assertion(other):
    assert not adjacent_field_conflict("Part number: DZ-630", other)


@pytest.mark.parametrize("quote", ["There is no explicit field.", "https://records.invalid/current", "", None])
def test_requires_an_explicit_literal_field(quote):
    assert not adjacent_field_conflict(quote, "Status: withdrawn")
