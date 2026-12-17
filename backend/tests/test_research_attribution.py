"""Synthetic ordinary observations evaluated under an optimistic verifier."""

import pytest

from app.research.evidence import claim_supported
from app.research.integrity import numerical_support, rate_periods
from test_research_graph import research


@pytest.mark.parametrize("observation", [
    "The weekly inspection counted 19 devices at Vale.",
    "A quarterly survey showed Vale has 19 devices.",
    "Our annual report says Vale has 19 devices.",
    "Vale has 19 devices according to the monthly bulletin.",
    "Vale has 19 devices, the daily press reports.",
])
def test_source_frequency_is_not_an_event_frequency(observation):
    assert not rate_periods(observation)
    assert claim_supported("fact", "Vale has 19 devices.", [observation])
    engine = research("Vale has 19 devices.", observation)
    engine.claims = [{"kind": "fact", "text": "Vale has 19 devices.", "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "complete"
    assert engine.claims[0]["independent_sources"] == 2


@pytest.mark.parametrize("claim,observation,expected", [
    ("Vale costs £38 monthly.", "The monthly fee for Vale is £38.", True),
    ("Winter costs £10 per year.", "Winter has an annual price of £10.", True),
    ("Gannet delivers 8 kg per day.", "The daily output of Gannet is 8 kg.", True),
    ("Vale costs £10 annually.", "The annual review says Vale costs £10.", False),
    ("Vale costs £10.", "The monthly charge for Vale is £10.", False),
    ("Vale costs £10.", "The quarterly installment is £10.", False),
    ("Vale costs £10 annually.", "Vale costs £10. An annual survey follows.", False),
    ("Vale costs £10 annually.", "Vale costs £10, paid monthly.", False),
])
def test_measure_period_follows_the_amount_or_its_noun_phrase(claim, observation, expected):
    assert numerical_support(claim, [observation]) is expected
    assert claim_supported("fact", claim, [observation]) is expected


@pytest.mark.parametrize("text,observation", [
    ("Flux grew by over 7%.", "Flux grew by at least 7%."),
    ("Fjord costs less than £35.", "Fjord costs no more than £35."),
    ("Sage requires 27 minutes.", "Sage requires around 27 minutes."),
    ("Purl debuted in 2018.", "Purl debuted after 2018."),
    ("Sage opened before 2020.", "Sage opened in 2020."),
    ("Enid opened on 2021-02-29.", "Enid opened on 2021-02-29."),
    ("Quill is certified.", "Quill was certified in 2002."),
    ("Quill is licensed.", "Quill was previously licensed."),
    ("Quill costs €28.", "Quill is expected to cost €28."),
    ("Seats are available to adults.", "Seats are available to everyone except adults."),
    ("Rook has 18 chairs.", "Routine checks at Rook counted 18 lamps."),
    ("Plover profit is €15.", "Reports show Plover revenue of €15."),
    ("Sage filed 8 complaints.", "Investigators say Sage resolved 8 complaints."),
    ("Shore employs Haul.", "Haul employs Shore."),
    ("Sun owes Oak €80.", "Oak owes Sun €80."),
    ("Vin purchased 18 units and provides insurance.", "Vin purchased 18 units."),
])
def test_adverse_passage_cannot_be_cited_as_corroborating_fact(text, observation):
    assert not claim_supported("fact", text, [observation])
    engine = research(text, observation)
    engine.claims = [{"kind": "fact", "text": text, "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert all("1" not in fact["evidence"] for fact in engine.claims if fact["kind"] == "fact")


def test_repeated_short_assertion_inside_a_separate_quotation_yields_one_origin():
    text = "Meals are available to all residents."
    engine = research(text, "Bulletin. " + text)
    engine.claims = [{"kind": "fact", "text": text, "evidence": ["0", "1"]}]
    engine.audit_final_claims()
    assert engine.result_quality == "partial"
    assert engine.claims[0]["independent_sources"] == 1
