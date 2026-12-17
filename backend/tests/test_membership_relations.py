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
