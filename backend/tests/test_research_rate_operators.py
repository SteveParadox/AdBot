"""Measurement verbs can bind a rate. A source attribution alone cannot."""

import pytest

from app.research.evidence import claim_supported
from app.research.integrity import numerical_support


@pytest.mark.parametrize("amount,observation,period", [
    ("Maple costs $99", "The Maple monthly subscription costs $99.", "month"),
    ("Maple costs $99", "The monthly rent for Maple totals $99.", "month"),
    ("Maple costs $99", "The quarterly maintenance of Maple cost $99.", "quarter"),
    ("Vale needs 14 kg", "The daily requirement for Vale totals 14 kg.", "day"),
    ("Maple sells 14 kg", "The weekly sales at Maple reached 14 kg.", "week"),
    ("Ridge costs €82", "An annual survey found Ridge costs €82.", None),
    ("Ridge costs €82", "The monthly study said Ridge costs €82.", None),
    ("Ridge costs €82", "The weekly survey found that Ridge costs €82.", None),
])
def test_attribution_with_reporting_or_measurement_verb(amount, observation, period):
    for claimed in (None, period or "year"):
        statement = amount + (" per " + claimed if claimed else "") + "."
        expected = claimed == period
        assert numerical_support(statement, [observation]) is expected
        assert claim_supported("fact", statement, [observation]) is expected
