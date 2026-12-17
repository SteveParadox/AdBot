"""Adversarial polarity, asserted role and scope checks across evidence paths."""
import pytest

from app.agent.classification import direct_assessment, grounded_assessment, reviewable
from app.agent.evidence_roles import retracted
from app.agent.membership import evaluate


@pytest.mark.parametrize("sentence", [
    "Atlas is a heat pump. Correction: Atlas is an air filter.",
    "Atlas is not a heat pump. Correction: Atlas is a heat pump.",
    "Atlas is a heat pump. That claim was false.",
    "A heat pump. For illustrative purposes only.",
    "Atlas is a heat pump. This listing was withdrawn.",
    "Atlas is a heat pump. That is unverified.",
    "Atlas is a heat pump. Not our offering.",
    "Atlas is a heat pump. This listing is a manual only.",
    "Atlas is a heat pump. It has been discontinued.",
    "Atlas is a heat pump if the proposed conversion is completed.",
    "Atlas is a heat pump, pending approval.",
    "Atlas is a heat pump. Retraction: the preceding claim was incorrect.",
    "Atlas is a heat pump. Revised product is a spare part.",
])
def test_retracted_and_conditional_evidence_never_establishes_either_polarity(sentence):
    row = dict(name="Atlas", description=sentence, subject="heat pumps", category="", quote=sentence)
    entity = "semantic:heat pumps"
    assert direct_assessment(entity, row) == ("unknown", None)
    answer, = evaluate([row], use_installed=False)
    assert answer["prediction"] == "unknown"
    for verdict in ("match", "excluded"):
        assert not grounded_assessment(verdict, sentence, row, entity)


def test_negative_prefix_of_the_objective_is_not_a_denial_of_it():
    sentence = "Axon is a non-contact thermometer."
    row = dict(name="Axon", description=sentence, subject="non-contact thermometers", category="", quote=sentence)
    assert direct_assessment("semantic:non-contact thermometers", row) == ("match", sentence)
    assert evaluate([row], use_installed=False)[0]["prediction"] == "match"
    assert direct_assessment("semantic:contact thermometers", row)[0] != "match"


def test_mention_as_topic_does_not_establish_audience_qualification():
    row = dict(name="Grant", description="Research funding for the historical study of pilots.",
               subject="research funding", objective="List research funding for pilots.")
    assert evaluate([row], model=object())[0]["prediction"] == "unknown"


def test_correction_as_a_product_function_is_not_a_retraction():
    assert not retracted("An automatic colour correction plug-in.")
    assert not retracted("Performs optical distortion correction.")


def test_identity_with_qualified_inflection_must_be_unconditional():
    from app.agent.membership_signals import read
    subject = "tuition awards for volunteers"
    text = "A tuition award for volunteers only if the grant is renewed."
    row = dict(subject=subject, name="Atlas", description=text, category="", quote=text)
    assert read(row, subject).needs_detail
    assert evaluate([row], model=object())[0]["prediction"] == "unknown"
    assert not grounded_assessment("match", text, row, "semantic:" + subject)
    assert not read({"description": "A thermal sensor triggers if the temperature rises."},
                    "thermal sensors").needs_detail


def test_competing_purpose_requires_relevant_functional_evidence():
    entity = "semantic:document scanners"
    for text in [
        "Peak is an optical device for capturing digital images of paper documents.",
        "Peak is a garden sprayer that waters trees in dry conditions.",
        "Peak is a document folder for carrying papers.",
        "Peak is a truck for moving documents.",
    ]:
        row = dict(name="Peak", description=text, category="", quote=text)
        assert not reviewable(entity, row)
        assert direct_assessment(entity, row)[0] == "unknown"
    text = "Peak is a document digitizer for optical conversion to electronic images."
    row = dict(name="Peak", description=text, category="", quote=text)
    assert grounded_assessment("match", text, row, entity)


def test_producing_another_product_does_not_establish_offering_membership():
    row = dict(name="Factory", description="This factory builds other power meters.", subject="power meters")
    assert evaluate([row], use_installed=False)[0]["prediction"] == "nonmatch"
