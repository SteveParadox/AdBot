"""Derived comparisons need both unambiguous operands and the right direction."""

import pytest

from app.research.comparison import comparison_number_supported
from app.research.contracts import Claim, Verification
from app.research.evidence import verified_claims


@pytest.mark.parametrize("claim,observations,accepted", [
    ("Slate costs 25% more than Taupe.", ["Slate costs €125.", "Taupe costs €100."], True),
    ("Slate costs 20% less than Taupe.", ["Taupe costs €125.", "Slate costs €100."], True),
    ("Slate costs 25% less than Taupe.", ["Slate costs €100.", "Taupe costs €125."], False),
    ("Slate is cheaper than Taupe.", ["Slate costs €100.", "Taupe costs €125."], True),
    ("Slate is cheaper than Taupe.", ["Slate costs €125.", "Taupe costs €100."], False),
    ("Slate is cheaper than Taupe.", ["Slate costs €100.", "Taupe costs $125."], False),
    ("Slate is cheaper than Taupe.", ["Slate weighs 4 kg.", "Taupe weighs 7 kg."], False),
    ("Slate is cheaper than Taupe.", ["Slate costs under €100.", "Taupe costs €125."], False),
    ("Slate is cheaper than Taupe.", ["Slate starts at €100.", "Taupe weighs 7 kg."], False),
    ("Slate is cheaper than Taupe.", ["Slate. A ticket costs €100.", "Taupe costs €125."], False),
    ("Slate is 3 kg lower than Taupe.", ["Slate weighs 4 kg.", "Taupe weighs 7 kg."], True),
    ("Slate costs 100% more than Taupe.", ["Slate costs €1.", "Taupe costs €0."], False),
    ("Slate costs 10% more than Taupe.", ["Slate costs €0.33.", "Taupe costs €0.30."], True),
    ("Slate is 5 percentage points higher than Taupe.", ["Slate had 15%.", "Taupe had 10%."], True),
    ("Slate is 5% higher than Taupe.", ["Slate had 15%.", "Taupe had 10%."], False),
])
def test_ordered_arithmetic(claim, observations, accepted):
    assert comparison_number_supported(claim, observations) is accepted


def test_implicit_label_must_still_be_distinct():
    assert comparison_number_supported(
        "The monitor costs €20 more than the office chair.",
        ["A monitor costs €210.", "The chair costs €190."],
        ("The desktop monitor", "The office chair"),
    )
    assert not comparison_number_supported(
        "The home chair costs €20 more than the office chair.",
        ["The chair costs €210.", "The chair costs €190."],
        ("The home chair", "The office chair"),
    )


def test_optimistic_provider_cannot_approve_reversed_relationship():
    sources = {k: {"id": k, "independence_group": k} for k in ("a", "b")}
    evidence = {"a": {"source_id": "a", "quote": "Astra costs €55."},
                "b": {"source_id": "b", "quote": "Lyra costs €44."}}
    check = Verification(checks=[{"claim": 0, "status": "supported", "evidence": ["a", "b"]}])
    bad = Claim(text="Astra is cheaper than Lyra.", kind="fact", evidence=["a", "b"])
    good = Claim(text="Astra costs 25% more than Lyra.", kind="fact", evidence=["a", "b"])
    assert not verified_claims([bad], check, evidence, sources)
    assert verified_claims([good], check, evidence, sources)[0]["text"] == good.text


@pytest.mark.parametrize("claim,first,second,expected", [
    ("Arden is cheaper than Peak.", "Arden costs €50 monthly.", "Peak costs €150 annually.", False),
    ("Arden is cheaper than Peak.", "Arden costs €50 monthly.", "Peak costs €90 a month.", True),
    ("Arden is cheaper than Peak annually.", "Arden costs €50 monthly.", "Peak costs €90 a month.", False),
    ("Arden is cheaper than Peak.", "The monthly rate at Arden is €50.", "Peak costs €90.", False),
])
def test_comparisons_do_not_mix_time_bases(claim, first, second, expected):
    assert comparison_number_supported(claim, [first, second]) == expected
