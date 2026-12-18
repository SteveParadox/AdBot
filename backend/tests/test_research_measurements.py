"""The agent and the public research service must see the same cited disputes."""
from types import SimpleNamespace

import pytest

from app.agent.claim_review import investigate
from app.agent.review_protocol import Assertion
from app.research.contracts import Mode
from app.research.graph import Observations
from test_research_graph import research


@pytest.mark.parametrize("passage,other,disputed", [
    ("Orchid costs €54. Delivery is included.", "Orchid costs €60.", True),
    ("This price includes tax. Orchid costs €54.", "Orchid costs €60.", True),
    ("Delivery takes 8 days. Orchid costs €54.", "Orchid costs €60.", True),
    ("Orchid costs €54. Willow costs €54.", "Willow costs €60.", False),
    ("Orchid costs €54. Delivery lasts 8 days.", "Delivery lasts 5 days.", False),
    ("Orchid costs €54. Orchid cost €54 in 2021.", "Orchid cost €60 in 2021.", False),
    ("Orchid costs €54. Orchid costs €54 per day.", "Orchid costs €60 per day.", False),
    ("Orchid costs €54. Orchid costs €54.", "Orchid costs €54.", False),
])
def test_only_the_cited_measurement_is_disputed(passage, other, disputed):
    claim = "Orchid is priced at €54."
    engine = research(passage, other, "Other information. Orchid costs €54.", mode=Mode.QUICK)
    ids = ["0", "2"]
    engine.claims = [{"text": claim, "kind": "fact", "evidence": ids}]
    engine.audit_final_claims()
    assert engine.metrics["disputed_claims"] == int(disputed)
    assert (engine.result_quality == "complete") is (not disputed)
    if disputed:
        assert all(row["kind"] == "excerpt" for row in engine.claims)
        assert engine.evidence_graph["conflicts"] == [
            {"evidence": ["0", "2", "1"], "reason": "different_value"}]

    index = Observations(engine.evidence)
    arguments = (Assertion(1, claim, tuple(ids)),)
    issues = investigate(arguments, {i: engine.evidence[i]["quote"] for i in ids},
                         SimpleNamespace(contrary=lambda text, checkpoint: index.contrary(text)))
    assert bool(issues) is disputed
    if disputed:
        assert issues[0].evidence == ("1",)


def test_cited_year_alone_cannot_transfer_a_different_measurement_dispute():
    quote = "In 2022 Fern processed 65 kg. In 2022 Fern processed 28 kg."
    untouched = "In 2022 Fern counted 8 orders."
    # A year in common does not make the unrelated order count disputed.
    engine = research(untouched + " " + quote, "In 2022 Fern processed 29 kg.")
    index = Observations(engine.evidence)
    issues = investigate((Assertion(1, "Fern counted 8 orders in 2022.", ("0",)),),
                         {"0": engine.evidence["0"]["quote"]},
                         SimpleNamespace(contrary=lambda text, checkpoint: index.contrary(text)))
    assert not issues
