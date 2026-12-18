"""Evidence must stay attached to the actor, purpose and time that it describes."""

import pytest

from app.agent.membership import evaluate


def assess(text, subject="freight elevators", model=None):
    item = {"name": "North", "subject": subject, "description": text, "objective": f"Find {subject}."}
    return evaluate([item], model=model, use_installed=False)[0]


@pytest.mark.parametrize("text,subject", [
    ("A counter showing the loads on a warehouse's freight elevator.", "freight elevators"),
    ("A carrier fitted inside the client's freight elevator.", "freight elevators"),
    ("A printout from freight elevators. Does not include the elevator.", "freight elevators"),
    ("Spacers used by freight elevator inspectors. We do not inspect elevators.", "freight elevator inspectors"),
    ("We no longer offer freight elevators. We sell cable instead.", "freight elevators"),
    ("Tuition awards for students researching teachers. Teachers cannot apply.", "tuition awards for teachers"),
])
def test_a_separate_actor_or_second_exclusion_cannot_turn_a_reference_into_an_offer(text, subject):
    result = assess(text, subject, model=object())
    assert result["prediction"] == "nonmatch"
    assert result["evidence"] and result["evidence"] in text


@pytest.mark.parametrize("text", [
    "We offer freight elevators. We do not sell freight elevators.",
    "We no longer offer freight elevators. We supply freight elevators.",
    "Our website lists freight elevators. The contract says freight elevators are excluded.",
    "We provide freight elevators. Freight elevators are explicitly excluded.",
    "A freight elevator. The listing is unverified.",
    "A sign for freight elevators. The same sign is explicitly excluded.",
])
def test_a_conflicting_affirmative_requires_abstention_even_if_its_negative_is_explicit(text):
    assert assess(text, model=object())["prediction"] == "unknown"


def test_coordinated_direct_offers_survive_earlier_references():
    result = assess("A display for a client's freight elevator. We also supply freight elevators.")
    assert result["prediction"] == "match"


def test_eligible_and_ineligible_audience_remains_unknown():
    result = assess("We offer tuition awards for teachers. Teachers cannot apply.", "tuition awards for teachers")
    assert result["prediction"] == "unknown"


class Scores:
    def __init__(self, *, supports):
        self.supports = supports
        self.calls = []

    def score(self, premise, claim, asset=None):
        self.calls.append((premise, claim))
        if asset:
            return (.01, .98, .01) if self.supports else (.98, .01, .01)
        return .98 if self.supports else .01


@pytest.mark.parametrize("text,subject,fragment", [
    ("We sell weather balloons. Radar sets will launch soon and are not yet available.",
     "portable radar systems", "We sell weather balloons."),
    ("We offer evening courses. The list of exercises is available on request.",
     "morning bus tickets", "We offer evening courses."),
    ("We send quote summaries but never issue quotes.",
     "quotation services", "We send quote summaries"),
    ("We supply cooling ducts. Heat pumps are explicitly excluded.",
     "heat pump installation", "We supply cooling ducts."),
    ("We no longer make hand drills. Hand clamps are still available.",
     "hand tools with a motor", "Hand clamps are still available."),
])
@pytest.mark.parametrize("supports", [False, True])
def test_a_limited_review_can_only_refute_an_unresolved_offering(text, subject, fragment, supports):
    model = Scores(supports=supports)
    result = assess(text, subject, model)
    assert result["prediction"] == ("unknown" if supports else "nonmatch")
    assert result["evidence"] == ("" if supports else text)
    assert len(model.calls) == 8
    assert all(text in pair for pair in model.calls[:6])
    assert all(pair[0] == fragment for pair in model.calls[6:])
    assert assess(text, subject)["prediction"] == "unknown"


@pytest.mark.parametrize("text", [
    "We supply machinery. Ask us about working with freight elevators.",
    "We supply machinery. Correction: we plan to introduce freight elevators.",
    "We sell cable. Our freight elevators are discontinued.",
    "We sell cable. They will start this winter and are not yet available.",
    "We sell freight elevators. The policy states that only stairs are provided.",
    "Declares freight elevators for sale. The contract rules out freight elevators.",
    "A quotation from freight elevators. It does not include freight elevators. We sell freight elevators.",
    "We provide freight elevators. Installation is under discussion.",
    "We used to sell freight elevators. Our current offering is unknown.",
])
def test_disputes_and_unresolved_references_cannot_be_released_for_rejection(text):
    assert assess(text, model=object())["prediction"] == "unknown"


def test_true_audience_and_later_dispute_take_precedence_over_an_incidental_mention():
    text = "Awards for students studying teachers. Teachers cannot apply. Teachers are eligible."
    assert assess(text, "awards for teachers", model=object())["prediction"] == "unknown"


def test_a_current_claim_does_not_inherit_the_denial_of_an_older_item_with_a_shared_modifier():
    text = "We no longer sell safety gloves. Safety boot repairs are still available."
    model = Scores(supports=True)
    assert assess(text, "boot repair services", model)["prediction"] == "match"
    assert all(text in pair for pair in model.calls)
    assert assess(text, "safety gloves", model)["prediction"] != "match"


def test_no_independent_identity_from_a_singular_audience_reference():
    text = "A sale catalog for the historical study of glass factories."
    assert assess(text, "sale catalogs for glass factories", model=object())["prediction"] == "unknown"


class Contextual(Scores):
    def __init__(self, full, *, weak=True):
        super().__init__(supports=True)
        self.full = full
        self.weak = weak

    def score(self, premise, claim, asset=None):
        self.calls.append((premise, claim))
        if asset:
            return (.01, .98, .01)
        if premise != self.full:
            return .01
        return .06 if self.weak else .99


@pytest.mark.parametrize("text,subject,phrase", [
    ("An office role selling rental contracts to van owners.", "van rental roles", "An office role"),
    ("Management lessons in Italian for new arrivals.", "technical books translated into Italian",
     "Management lessons"),
    ("Construction materials for wooden hulls. Yard owners also buy these panels.",
     "wooden sailboats", "Construction materials"),
    ("We offer leather cutting services for designers.", "leather printing services",
     "We offer leather cutting services"),
])
def test_weak_support_for_a_modifier_does_not_establish_the_requested_product(text, subject, phrase):
    model = Contextual(text)
    assert assess(text, subject, model)["prediction"] != "match"
    assert len(model.calls) == 8
    assert all(text in pair for pair in model.calls[:6])
    assert all(pair[0] == phrase for pair in model.calls[6:])


@pytest.mark.parametrize("text,subject", [
    ("We offer roadside assistance for cars. We also sell electric vehicles.", "battery powered cars"),
    ("A dispenser for keeping glassware clean.", "glassware washing equipment"),
    ("A camera operator and sound technician working in tandem.", "assistant technician"),
])
def test_real_second_offers_and_functional_purposes_cannot_be_removed_from_evidence(text, subject):
    model = Contextual(text)
    assess(text, subject, model)
    assert all(text in pair for pair in model.calls)


def test_ambiguous_intent_does_not_force_a_participle_challenge():
    # A noun phrase followed by "plans to" can also announce future work.
    text = "An office role selling rental plans to van owners."
    assert assess(text, "van rental roles", model=object())["prediction"] == "unknown"


@pytest.mark.parametrize("text", [
    "A temperature monitor reporting progress inside customers' drying ovens.",
    "A wireless timer that controls the heat in your drying oven.",
    "A power module installed in an existing drying oven.",
    "A display that interfaces directly with the buyer’s drying oven.",
    "A display that interfaces directly with the buyer's drying oven.",
    "A cartridge interacting with a separate drying oven.",
    "A status meter used in tandem with a separate drying oven.",
    "A monitor linked with a separate drying oven.",
    "A cartridge mounted in drying ovens.",
    "A sensor attached to an operator's drying oven.",
])
def test_an_external_host_needs_detection_before_interpreting_a_bundle(text):
    result = assess(text, "drying ovens", model=object())
    assert result["prediction"] == "nonmatch"


@pytest.mark.parametrize("text", [
    "A drying oven. This listing is no longer active.",
    "A drying oven. The offer has expired.",
    "A drying oven. New shipments will start after approval.",
    "We produce drying ovens. They are only a proposal.",
    "Formerly a drying oven. It is now a cupboard.",
    "A drying oven was used while testing this sample.",
])
def test_a_stale_or_unestablished_activity_cannot_be_made_current_by_a_confident_model(text):
    assert assess(text, "drying ovens", model=Scores(supports=True))["prediction"] != "match"


@pytest.mark.parametrize("text", [
    "A drying oven. Temperature logging is available as an optional extra.",
    "A drying oven and temperature monitor are included together.",
    "A cupboard with a separate drying oven.",
    "A cabinet with a separate drying oven included.",
    "Formerly a drying oven supplier. We now sell drying ovens.",
    "We provide a module for a buyer’s drying oven. We also sell drying ovens.",
    "We sell drying ovens. A legacy offer for replacement parts has expired.",
    "A drying oven that measures heat inside the chamber.",
    "A drying oven with a status display.",
])
def test_narrow_attachment_and_status_guards_allow_a_real_primary_offering(text):
    assert assess(text, "drying ovens", model=Scores(supports=True))["prediction"] == "match"
