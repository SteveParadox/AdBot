"""Do not transfer evidence from a hosted device or a manipulated object."""
import pytest

from app.agent.classification import direct_assessment, grounded_assessment
from app.agent.membership import evaluate


class Optimistic:
    """Assume every entailment check would agree, even on misleading evidence."""
    def score(self, premise, claim, asset=None):
        return (.001, .001, .998) if asset else .999


def fixture(subject, description, *, label=None):
    label = subject if label is None else label
    return {"name": "Ember", "subject": subject, "description": description, "label": label,
            "quote": f"Ember {label} {description}", "category": label}


@pytest.mark.parametrize("subject,description", [
    ("thermal cameras", "Mount your thermal camera above the door using this arm."),
    ("signal analyzers", "Protect an existing signal analyzer from vibration."),
    ("headsets", "Store your headset in this folding cradle."),
    ("soil probes", "Reads soil probe output in a separate application."),
    ("humidity sensors", "Displays humidity sensor data on your desktop."),
    ("wind turbines", "Collect wind turbine readings on a laptop."),
    ("document scanners", "Relays document scanner signals over a wireless connection."),
])
def test_operating_on_the_requested_device_or_its_output_does_not_offer_it(subject, description):
    item = fixture(subject, description)
    entity = "semantic:" + subject
    assert evaluate([item], model=Optimistic())[0]["prediction"] == "nonmatch"
    assert direct_assessment(entity, item)[0] != "match"
    assert not grounded_assessment("match", description, item, entity)


@pytest.mark.parametrize("text", [
    "Try one of our metal detectors.", "Order one of our metal detectors.",
    "Reserve any of our metal detectors.", "Choose one of our metal detectors.",
])
def test_a_selection_of_the_vendors_own_offerings_is_not_an_external_reference(text):
    assert evaluate([fixture("metal detectors", text)], use_installed=False)[0]["prediction"] == "match"


@pytest.mark.parametrize("text", [
    "A holder for one of our metal detectors.", "Try one of our metal detector accessories.",
    "One of our metal detector instructors.", "Try one of our metal detector repair plans.",
])
def test_choice_of_an_accessory_does_not_imply_inclusion(text):
    assert evaluate([fixture("metal detectors", text)], use_installed=False)[0]["prediction"] != "match"


@pytest.mark.parametrize("text", [
    "Ember is a humidity sensor. It displays its own readings on its screen.",
    "Ember is a humidity sensor. It includes mounting hardware.",
    "Ember is a humidity sensor. The authors confirmed the original claim.",
    "Ember is a humidity sensor. The laboratory validates the rating.",
    "We also supply humidity sensors.",
])
def test_a_first_party_feature_or_a_separate_direct_offer_is_preserved(text):
    assert evaluate([fixture("humidity sensors", text)], use_installed=False)[0]["prediction"] == "match"


@pytest.mark.parametrize("subject,text", [
    ("portable projectors", "Create projection devices that cover the entire ceiling."),
    ("teaching materials", "Generate lesson plans that adapt to your students."),
    ("music production software", "Open existing songs for translation into other languages."),
])
def test_creation_and_processing_of_existing_inputs_need_independent_offering_evidence(subject, text):
    row = fixture(subject, text, label="")
    assert evaluate([row], model=Optimistic())[0]["prediction"] != "match"
    assert not grounded_assessment("match", text, row, "semantic:" + subject)


@pytest.mark.parametrize("label", ["Non-contact instrument", "Not a contact instrument", "Non-contact instruments"])
def test_negated_labels_prevent_an_unqualified_positive_without_proving_exclusion(label):
    item = fixture("contact instruments", "", label=label)
    assert direct_assessment("semantic:contact instruments", item) == ("unknown", None)
    assert evaluate([item], use_installed=False)[0]["prediction"] == "unknown"
    description = "We sell contact instruments."
    conflict = fixture("contact instruments", description, label=label)
    assert direct_assessment("semantic:contact instruments", conflict)[0] == "unknown"
    assert evaluate([conflict], model=Optimistic())[0]["prediction"] == "unknown"
    assert not grounded_assessment("match", description, conflict, "semantic:contact instruments")


def test_hyphenated_class_is_not_the_opposite_of_itself():
    item = fixture("non-contact instruments", "", label="Non-contact instrument")
    assert evaluate([item], use_installed=False)[0]["prediction"] == "match"
