"""The same paragraph can support one request and rule out another."""
import pytest

from app.agent.membership import evaluate
from app.agent.membership_signals import read


class Agree:
    """A too-agreeable classifier must not override a structural veto."""

    def __init__(self):
        self.calls = []

    def score(self, premise, claim, asset=None):
        from app.agent.offline_nli import COUNTER, RERANKER
        self.calls.append((premise, claim))
        if asset == RERANKER:
            return 4.
        return (.01, .98, .01) if asset == COUNTER else .98


def decide(text, subject, *, model=None, objective=None):
    item = {"id": "1", "name": "Summit", "subject": subject, "description": text,
            "objective": objective or f"List all {subject}."}
    return evaluate([item], model=model or Agree(), use_installed=False)[0]


@pytest.mark.parametrize("text", [
    "We offer instrument rentals. The contract does not include free delivery.",
    "No booking fee applies. We provide instrument rentals for the summer season.",
    "We offer instrument rentals. The collection sheet records each handover. No cash is accepted.",
    "The payment counter is closed on Fridays. We offer instrument rentals. We do not accept cash at the counter.",
    "We offer instrument rentals. A different rate applies on Sundays. We do not charge a deposit on Sundays.",
])
def test_unrelated_conditions_do_not_contradict_a_present_offer(text):
    assert not read({"description": text}, "instrument rentals").conflict
    assert decide(text, "instrument rentals")["prediction"] == "match"


@pytest.mark.parametrize("text", [
    "We offer instrument rentals. The contract states that instrument rentals are excluded.",
    "We offer instrument rentals. They are not available.",
    "We offer instrument rentals. The contract says only repairs are provided.",
    "We offer instrument rentals. The terms explicitly rule them out.",
    "We offer instrument rentals. Terms vary. We never rent out instruments.",
    "We offer instrument rentals. Actually this is just a proposal.",
    "We offer instrument rentals. The booking page says we do not offer this service.",
])
def test_current_contradiction_cannot_be_ignored(text):
    assert decide(text, "instrument rentals")["prediction"] == "unknown"


@pytest.mark.parametrize("text", [
    "Send a note to order instrument rentals for the weekend. We deliver on Fridays.",
    "Current students qualify for our instrument rentals. Choose a term and collect the equipment in person.",
])
def test_transaction_language_does_not_make_the_offering_an_accessory(text):
    assert not read({"description": text}, "instrument rentals").secondary
    assert decide(text, "instrument rentals")["prediction"] == "match"


@pytest.mark.parametrize("text", [
    "We sell protective cases. Instrument rentals are provided by a separate company.",
    "The instrument rentals are handled by another operator. We only sell strings.",
    "We offer calibration for instrument rentals. This listing covers the inspection service only.",
    "We repair instruments. A partner offers instrument rentals.",
    "We store instruments. Instrument rentals are on our roadmap.",
    "We provide storage. Our former supplier offers instrument rentals to customers directly.",
])
def test_merely_describing_another_providers_service_cannot_qualify(text):
    assert decide(text, "instrument rentals")["prediction"] != "match"


@pytest.mark.parametrize("text", [
    "An app to book instrument rentals from other companies.",
    "A referral service to obtain instrument rentals at other stores.",
    "We do not help people to order instrument rentals.",
    "Our partners sell the equipment. Call them to book instrument rentals.",
    "We provide instrument rentals. The attached contract expressly excludes them.",
    "We offer instrument rentals. Our published terms explicitly prohibit them.",
    "No longer offered. Instrument rentals are our service.",
    "Find our locations. We offer instrument rentals. We never offer instrument rentals.",
    "We offer instrument rentals. Our terms do not allow them.",
    "We offer instrument rentals. The new notice says these are no longer provided.",
])
def test_no_false_offer_after_adverse_or_referral_language(text):
    assert decide(text, "instrument rentals")["prediction"] != "match"


@pytest.mark.parametrize("text", [
    "The instrument rentals are provided by our teachers.",
    "A partner offers delivery, but we offer instrument rentals for schools.",
    "We provide instrument rentals. Contrary to our leaflet, delivery is not free.",
    "A second company provides support. Our team handles instrument rentals every weekend.",
])
def test_own_service_is_not_a_referral(text):
    assert decide(text, "instrument rentals")["prediction"] == "match"


def test_provider_attribution_precedes_label_and_model_review():
    from app.agent.classification import direct_assessment, grounded_assessment
    subject = "instrument rentals"
    text = "We sell cases. A partner provides instrument rentals."
    row = {"id": "1", "name": "Summit", "category": subject, "description": text,
           "quote": f"Summit\n{subject}\n{text}"}
    entity = "semantic:" + subject
    assert direct_assessment(entity, row)[0] == "unknown"
    assert not grounded_assessment("match", text, row, entity)
    assert evaluate([{**row, "label": subject, "subject": subject}], model=Agree())[0]["prediction"] != "match"


def test_keep_publication_evidence_when_requested_outside_the_subject():
    from app.agent.membership import prepare, Review
    description = "The editors published this page yesterday. We hire out equipment by the week."
    result = prepare({"subject": "instrument rentals", "description": description, "name": "Summit",
                      "objective": "Find instrument rentals published yesterday."})
    assert isinstance(result, Review) and result.evidence == description


@pytest.mark.parametrize("text", [
    "No longer offered. Summit is an instrument rental.",
    "This is an instrument rental. The policy prohibits it.",
])
def test_no_direct_identity_through_an_unqualified_withdrawal(text):
    result = evaluate([{"subject": "instrument rentals", "name": "Summit", "description": text}],
                      use_installed=False)
    assert result[0]["prediction"] == "unknown"


@pytest.mark.parametrize("text", [
    "We offer instrument rentals. The booking form disallows this service.",
    "We provide instrument rentals. The same service cannot be booked.",
    "We provide instrument rentals. The accompanying description says the service is unavailable.",
    "We offer instrument rentals. The contract does not specify whether customers qualify.",
])
def test_incompatible_or_missing_evidence_blocks_a_decision(text):
    assert decide(text, "instrument rentals")["prediction"] == "unknown"


class Comparison(Agree):
    def __init__(self, *, first, second, functional_only=False):
        super().__init__()
        self.first, self.second, self.functional_only = first, second, functional_only
        self.usage = {"unavailable": 0}

    def score(self, premise, claim, asset=None):
        from app.agent.offline_nli import COUNTER, Unavailable
        result = super().score(premise, claim, asset)
        if claim.startswith("They offer "):
            return self.first
        if premise.startswith("Customer request:"):
            if self.second is None:
                raise Unavailable("Budget spent")
            return self.second
        if self.functional_only and not claim.startswith("They provide "):
            return (.4, .01, .59) if asset == COUNTER else .01
        return result


REQUEST = "Find overnight canoe storage with covered access. I arrive late."
DESCRIPTION = "Your boat can stay in our locked shed. Access is through an open yard."
YES, NO, UNSURE = (.01, .98, .01), (.98, .01, .01), (.01, .01, .98)


@pytest.mark.parametrize("second,verdict", [(NO, "nonmatch"), (UNSURE, "unknown"), (YES, "unknown"), (None, "unknown")])
def test_full_request_can_refute_a_plausible_subject(second, verdict):
    model = Comparison(first=NO, second=second)
    result = decide(DESCRIPTION, "canoe storage", model=model, objective=REQUEST)
    assert result["prediction"] == verdict
    assert len(model.calls) == 8
    assert model.calls[-2] == (DESCRIPTION, "They offer overnight canoe storage with covered access.")
    assert REQUEST in model.calls[-1][0] and DESCRIPTION in model.calls[-1][0]
    assert model.usage["unavailable"] == (second is None)
    assert result["evidence"] == (DESCRIPTION if verdict == "nonmatch" else "")


@pytest.mark.parametrize("first,second,match", [(YES, YES, True), (UNSURE, YES, False), (YES, UNSURE, False)])
def test_full_function_can_recover_a_paraphrase_only_with_both_request_checks(first, second, match):
    model = Comparison(first=first, second=second, functional_only=True)
    result = decide(DESCRIPTION, "canoe storage", model=model)
    assert (result["prediction"] == "match") is match
    if match:
        assert result["method"] == "request_entailment" and result["evidence"] == DESCRIPTION
    assert len(model.calls) <= 8


def test_partial_noun_or_audience_referral_cannot_promote_a_function():
    for subject in ("commercial canoe storage", "storage for kayaks"):
        model = Comparison(first=YES, second=YES, functional_only=True)
        result = decide(DESCRIPTION + " This facility is suitable for kayaks.", subject, model=model)
        assert result["prediction"] != "match"
        assert len(model.calls) <= 8


@pytest.mark.parametrize("adverse", [
    "The policy does not permit it.", "They are not permitted.", "We no longer provide these.",
    "We do not carry them.", "Not currently available.", "The terms don't cover that.",
])
def test_unresolved_reference_blocks_direct_membership_in_both_orders(adverse):
    for text in (f"{adverse} Summit is an instrument rental.", f"Summit is an instrument rental. {adverse}"):
        assert decide(text, "instrument rentals")["prediction"] == "unknown"


def test_a_secondary_provider_cannot_erase_the_sellers_own_qualified_offer():
    text = "A partner offers instrument rentals. We also provide instrument rentals for beginners."
    reading = read({"description": text}, "instrument rentals")
    assert not reading.secondary and not reading.explicit_offer
    assert decide(text, "instrument rentals")["prediction"] == "match"


def test_word_in_subject_is_not_a_dispute():
    text = "Summit is a conflict resolution service. We help families."
    assert decide(text, "conflict resolution services")["prediction"] == "match"


@pytest.mark.parametrize("text", [
    "These clamps let you secure a survey pole against the rail. Each kit contains two fasteners.",
    "A connector allows you to mount a survey pole in the corner.",
    "This pouch lets you carry a survey pole. It has two reinforced straps.",
    "We will introduce a survey pole next year. For now we only sell handles.",
    "New models are planned. We plan to launch a survey pole once funding is secured.",
])
def test_user_owned_and_deferred_equipment_is_not_evidence_of_supply(text):
    assert decide(text, "survey poles")["prediction"] != "match"


@pytest.mark.parametrize("text", [
    "I run a community room. You must arrange the food service yourself.",
    "Our shop ships the ice packs. Make a separate booking with another company for food preparation.",
    "We rent the room. For the menu, please make a separate appointment with the cook.",
])
def test_a_referral_does_not_support_an_unstated_function(text):
    assert decide(text, "catering", model=Agree())["prediction"] != "match"


def test_planned_activity_for_another_item_does_not_withdraw_a_current_offer():
    assert decide("We offer survey poles. We will introduce a new case next year.", "survey poles")["prediction"] == "match"


def test_a_negative_subtype_is_different_from_a_withdrawn_offer():
    text = "Rain shelters. These are not permanent installations."
    assert not read({"description": text}, "rain shelters").conflict
    assert read({"description": "Rain shelters. These are not available."}, "rain shelters").conflict


def test_a_benign_adjunct_ending_in_a_pronoun_does_not_withdraw_an_offer():
    text = "We supply storage racks for fragile objects. Inspect the objects without moving them."
    assert not read({"description": text}, "storage racks").conflict


def test_only_the_task_assigned_to_the_customer_is_unresolved():
    text = "We lift your furniture into the new apartment. You must arrange insurance yourself."
    transport = read({"description": text}, "furniture moving services")
    insurance = read({"description": text}, "furniture insurance services")
    assert not transport.needs_detail
    assert insurance.needs_detail
