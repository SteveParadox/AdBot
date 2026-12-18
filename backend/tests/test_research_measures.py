"""Numerical evidence must preserve scope, units, identity and column."""

import json

import pytest

from app.research.integrity import numerical_support


@pytest.mark.parametrize("claim,statement", [
    ("Railcar T12 costs €100.", "Railcar T11 costs €100."),
    ("The rate is 5 mg.", "The rate is 5 mg/kg."),
    ("The rate is 5 mg/kg.", "The rate is 5 mg per day."),
    ("The shield weighs 7 grams.", "The shield weighs 7 kilograms."),
    ("The town pays €42.", "The town pays €42 per day."),
    ("The amount is €23.", "The amount is €1 23."),
    ("The amount is €1.2.", "The amount is €1.2e7."),
    ("The amount is €5.", "The amount is €5m."),
    ("It costs €25.", "It costs €25 to €50."),
    ("It costs €25.", "It costs €25–€50."),
    ("It costs €25.", "It costs at least €25."),
    ("It costs €25.", "It costs approximately €25."),
    ("It costs €25.", "It does not cost €25."),
    ("It costs €25.", "It might cost €25."),
    ("It costs €25.", "It would cost €25 if approved."),
])
def test_misleading_numeric_evidence_is_rejected(claim, statement):
    assert not numerical_support(claim, [statement])


@pytest.mark.parametrize("claim,statement", [
    ("Railcar T12 costs €99.", "Railcar T11 costs €100. Railcar T12 costs €99."),
    ("The shield weighs 7 kilograms.", "The shield weighs 7 kg."),
    ("The length is 9 m.", "The length is 9 metres."),
    ("The dosage is 5 mg/day.", "The dosage is 5 mg per day."),
    ("It costs €25.", "It costs 25 euros."),
    ("It costs at least €25.", "It costs at least 25 euros."),
    ("The price is 1234.56 EUR.", "The price is €1\u202f234,56."),
    ("The price is 1000000 EUR.", "The price is €1 000 000."),
])
def test_normalized_numeric_and_units(claim, statement):
    assert numerical_support(claim, [statement])


@pytest.mark.parametrize("claim,works", [
    ("Pipit revenue in 2024 was €70.", True),
    ("Pipit revenue in 2025 was €80.", True),
    ("Pipit revenue in 2024 was €80.", False),
    ("Pipit revenue in 2024 was 70.", False),
    ("Pipit revenue in 2024 was $70.", False),
    ("Pipit revenue was 2024.", False),
    ("Jay revenue in 2025 was €80.", False),
])
def test_header_qualification_is_bound_to_column(claim, works):
    observed = {"first_row": ["Name", "Revenue 2024 (EUR)", "Revenue 2025 (EUR)"],
                "cells": ["Pipit", "70", "80"]}
    assert numerical_support(claim, [json.dumps(observed)]) is works


@pytest.mark.parametrize("record", [
    {"cells": ["Gold", "23"]},
    {"cells": ["Gold", "23"], "first_row": ["Item"]},
    {"cells": ["Gold", "23"], "first_row": ["Item", "Item"]},
    {"cells": ["Gold", "23"], "first_row": ["Item", ""]},
    {"cells": ["Gold", "23"], "first_row": ["Item", None]},
])
def test_table_requires_aligned_metadata(record):
    assert not numerical_support("23", [json.dumps(record)])


@pytest.mark.parametrize("claim,statement,accepted", [
    ("Birch price is €39.", "Birch costs €39.", True),
    ("Birch costs €39 annually.", "Birch costs €39.", False),
    ("Arden costs €50.", "Arden costs €50 monthly.", False),
    ("Basin production was 14 kg.", "Basin produces 14 kg daily.", False),
    ("Arden costs €50 annually.", "Arden costs €50 per year.", True),
    ("Arden costs €50 monthly.", "Arden costs €50 a month.", True),
    ("Arden costs €50 quarterly.", "Arden costs €50 each quarter.", True),
    ("Arden costs €50 a week.", "Arden costs €50 per year.", False),
    ("Arden costs €50 a month.", "Arden costs €50 annually.", False),
    ("Arden discount is €50.", "Arden costs €50.", False),
    ("Mere costs €42 yearly.", "The annual report says Mere costs €42.", False),
    ("Mere costs €42 per month.", "Mere costs €42 per month billed annually.", False),
])
def test_recurring_amount_requires_the_stated_period_and_role(claim, statement, accepted):
    from app.research.evidence import claim_supported

    assert claim_supported("fact", claim, [statement]) == accepted
