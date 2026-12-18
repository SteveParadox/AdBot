"""Tests of who offers an item and which claim an uncertainty qualifies."""

import pytest

from app.agent.membership import evaluate
from app.agent.membership_signals import read


class _UnsupportedScope:
    def __init__(self):
        self.hypotheses = []

    def score(self, premise, hypothesis, asset=None):
        self.hypotheses.append(hypothesis)
        if hypothesis in {"They notify passengers.", "I can reserve airport shuttles."}:
            return (.01, .01, .98) if asset else .01
        return (.001, .998, .001) if asset else .999


def row(subject, description, suffix=""):
    return {"name": "Meridian", "description": description, "subject": subject,
            "objective": f"Find {subject}{suffix}."}


@pytest.mark.parametrize("text", [
    "A directory for contractors who provide structural surveys.",
    "A protective case for an underwater long-range camera.",
    "Workshop on establishing a structural survey practice.",
    "A guide documenting how structural surveys are carried out.",
    "Administrative help for contractors setting up structural surveys.",
    "A spare lens for underwater cameras. No camera included.",
])
def test_indirect_agent_and_related_object_can_never_lend_their_capability(text):
    subject = "underwater cameras" if "camera" in text else "structural surveys"
    item = row(subject, text)
    decision, = evaluate([item], model=object())
    assert decision["prediction"] == "nonmatch"
    assert decision["evidence"] == text


@pytest.mark.parametrize("subject,text", [
    ("typesetting software", "This application is typesetting software. It only prints and offers no typesetting."),
    ("daytime internships", "Internship at a school. Working hours not stated."),
    ("seasonal positions", "Office vacancy. Contract period to be decided."),
    ("approved training", "Training program. Ask which accreditations are included."),
])
def test_competing_current_claims_and_missing_requirements_abstain(subject, text):
    decision, = evaluate([row(subject, text)], model=object())
    assert decision["prediction"] == "unknown"
    assert not decision["evidence"]


def test_operating_hypothetical_is_distinct_from_unverified_claim():
    assert not read({"description": "Shows a warning before loads are expected to exceed the limit."},
                    "load detectors").needs_detail
    assert not read({"description": "Indicates when a line could become overloaded."},
                    "load detectors").needs_detail
    assert read({"description": "A device expected to display warnings."}, "load detectors").needs_detail
    assert read({"description": "This may be an alarm."}, "load detectors").needs_detail


@pytest.mark.parametrize("suffix,claim", [
    (" that notify passengers", "They notify passengers."),
    (" that I can reserve", "I can reserve airport shuttles."),
])
def test_relative_requirement_has_its_own_scope_probe(suffix, claim):
    item = row("airport shuttles", "Transport connecting the city center and airport.", suffix)
    model = _UnsupportedScope()
    result, = evaluate([item], model=model)
    assert result["prediction"] == "unknown"
    assert model.hypotheses[-2:] == [claim, claim]
    assert len(model.hypotheses) == 8


@pytest.mark.parametrize("subject,suffix", [
    ("airport shuttles for wheelchair users", ""),
    ("airport shuttles", " for wheelchair users"),
])
@pytest.mark.parametrize("second,expected", [
    ((.01, .82, .17), "match"),
    ((.01, .1, .89), "unknown"),
    ((.31, .65, .04), "unknown"),
])
def test_recipient_inside_or_outside_the_noun_phrase_needs_applicable_evidence(subject, suffix, second, expected):
    class Applicability(_UnsupportedScope):
        def score(self, premise, hypothesis, asset=None):
            if hypothesis.startswith("This offering is intended for"):
                self.hypotheses.append(hypothesis)
                return (.02, .11, .87)
            if hypothesis.startswith("This can serve"):
                self.hypotheses.append(hypothesis)
                return second
            return super().score(premise, hypothesis, asset)

    item = row(subject, "Door-to-door airport shuttle with a ramp and secure seating for mobility aids.", suffix)
    model = Applicability()
    result, = evaluate([item], model=model)
    assert result["prediction"] == expected
    assert model.hypotheses[-2:] == [
        "This offering is intended for wheelchair users.", "This can serve wheelchair users.",
    ]
    assert len(model.hypotheses) == 8


def test_role_probe_is_identical_in_ranking_and_evaluation():
    from app.agent.membership import role_claim

    model = _UnsupportedScope()
    item = row("airport shuttles", "Transport connecting the city center and airport.")
    evaluate([item], model=model)
    claim = role_claim(item["subject"])
    assert claim == "This listing is for an airport shuttle itself."
    assert model.hypotheses.count(claim) == 1


def test_status_language_has_different_meaning_as_a_modifier():
    from app.agent.evidence_roles import status_only

    assert status_only("Availability: Fridays only")
    assert status_only("Call about availability.")
    assert status_only("Check availability with the organizer.")
    assert not status_only("A station availability dashboard with live updates.")


def test_missing_recipient_is_not_waived_when_the_relative_clause_is_supported():
    class OnlyOperation(_UnsupportedScope):
        def score(self, premise, hypothesis, asset=None):
            self.hypotheses.append(hypothesis)
            if hypothesis.startswith("This offering is intended for"):
                return (.001, .001, .998)
            return (.001, .998, .001) if asset else .999

    item = row("airport shuttles for students", "Door-to-door transport with live flight updates.",
               " that provide live updates")
    model = OnlyOperation()
    result, = evaluate([item], model=model)
    assert result["prediction"] == "unknown"
    assert len(model.hypotheses) == 8
    assert model.hypotheses[-2:] == ["They provide live updates.", "This offering is intended for students."]
    assert "This listing is for an airport shuttle for students itself." in model.hypotheses


def test_preposition_in_a_compound_does_not_turn_the_object_into_an_accessory():
    assert not read({"description": "Door-to-door airport shuttle."}, "airport shuttles").secondary
    assert not read({"description": "End-to-end messaging service."}, "messaging services").secondary
    assert read({"description": "Terminal maps for airport shuttles."}, "airport shuttles").secondary


@pytest.mark.parametrize("sentence", [
    "It shows distances in meters.",
    "The operator carries it by hand.",
    "They used it outdoors.",
])
def test_a_finite_action_does_not_contradict_a_stated_identity(sentence):
    text = "Meridian is a laser rangefinder. " + sentence
    decision, = evaluate([row("laser rangefinders", text)], use_installed=False)
    assert decision["prediction"] == "match"


@pytest.mark.parametrize("sentence", [
    "A mechanical rangefinder.",
    "An insulated carrying case.",
    "It supplies carrying straps only.",
    "It is really a spare cable.",
    "It is not a laser rangefinder.",
])
def test_competing_noun_phrase_or_explicit_reversal_still_blocks_a_direct_match(sentence):
    text = "Meridian is a laser rangefinder. " + sentence
    decision, = evaluate([row("laser rangefinders", text)], use_installed=False)
    assert decision["prediction"] == "unknown"


def test_work_submitted_for_review_does_not_become_a_review_of_the_requested_item():
    from app.agent.evidence_roles import secondary_role

    subject = "typesetting tools"
    assert not secondary_role("Format text and send proofs to the publisher for review.", subject)
    assert secondary_role("A customer review of typesetting tools.", subject) == "reference"


def test_joint_offering_and_compatibility_are_distinct():
    assert read({"description": "Lens and rangefinder combined in one housing."},
                "rangefinders").features["assertion"]
    assert not read({"description": "A camera with a built-in rangefinder."}, "rangefinders").secondary
    assert not read({"description": "A camera with an optical rangefinder."}, "rangefinders").secondary
    for text in ("An adapter compatible with a rangefinder.", "A clip for use with an optical rangefinder."):
        assert read({"description": text}, "rangefinders").secondary


class _IndependentClaims:
    def __init__(self, whole, details):
        self.whole, self.details = whole, details
        self.calls = []

    def score(self, premise, hypothesis, asset=None):
        self.calls.append((premise, hypothesis))
        if asset is not None:
            return (.001, .998, .001) if self.whole > .5 else (.998, .001, .001)
        if premise.startswith("It records"):
            return self.details.pop(0)
        return self.whole


@pytest.mark.parametrize("whole,details,expected", [
    (.998, [.01, .01], "nonmatch"),
    (.998, [.01, .99], "unknown"),
    (.001, [.99, .99], "unknown"),
])
def test_disjoint_named_identity_requires_standalone_functional_support(whole, details, expected):
    text = "Meridian is an accounting ledger. It records the dates and fees for work done by other firms."
    item = row("automatic maintenance schedulers", text)
    model = _IndependentClaims(whole, details)
    result, = evaluate([item], model=model)
    assert result["prediction"] == expected
    assert len(model.calls) == 8
    assert all(text in pair for pair in model.calls[:6])
    assert all(premise == text.split(". ", 1)[1] for premise, _ in model.calls[-2:])


@pytest.mark.parametrize("identity,usage", [(-6., 6.), (6., -6.)])
def test_strong_topic_or_role_alone_is_insufficient(identity, usage):
    from app.agent.membership_calibration import verdict

    features = {
        "assertion": 0., "offering": identity, "role_entailment": identity,
        "function": usage, "suffix_entailment": usage, "focus_entailment": 6.,
    }
    assert verdict(features, (.01, .01, .98)) != "match"


def test_additional_objective_qualifier_never_overwrites_an_existing_exclusion():
    item = row("tuition awards for volunteers", "Tuition awards for residents. Volunteers are ineligible.",
               " for residents")
    decision, = evaluate([item], model=object())
    assert decision["prediction"] == "nonmatch"
    item["description"] = "Tuition awards."
    decision, = evaluate([item], model=object())
    assert decision["prediction"] == "unknown"
