"""Cross-domain parsing, subject intent, and attribution across complete clauses."""

import pytest

from app.agent.membership_signals import read


@pytest.mark.parametrize("follow_up", [
    ". Who can help?",
    "? Which organizations qualify?",
    "! Which ones can I book?",
    "; who runs them?",
])
def test_new_sentence_is_not_a_relative_clause(follow_up):
    item = {"description": "An adult swim class in the town pool.",
            "objective": "Find swimming lessons for adults" + follow_up}
    reading = read(item, "swimming lessons for adults")
    assert reading.audience == "adults"
    assert not reading.requirement
    assert not reading.features["scope_gap"]


@pytest.mark.parametrize("relative", ["that", "which", "who"])
def test_in_sentence_relative_clause_remains_a_constraint(relative):
    item = {"description": "Local restoration work.",
            "objective": f"Find restorers {relative} work on stained glass. Which ones are nearby?"}
    reading = read(item, "restorers")
    assert reading.requirement == "work on stained glass"
    assert reading.features["scope_gap"]


def test_subject_inside_another_word_cannot_capture_the_qualifier():
    item = {"description": "Sweeping, shelving and inventory.",
            "objective": "For workshops for adults, find shops that provide safety training."}
    reading = read(item, "shops")
    assert not reading.audience
    assert reading.requirement == "provide safety training"


def test_standalone_for_phrase_keeps_its_recipient():
    item = {"description": "Holiday classes.",
            "objective": "Find swimming lessons. For toddlers only."}
    reading = read(item, "swimming lessons")
    assert reading.audience == "toddlers only"
    assert reading.features["scope_gap"]


def _request(subject, description):
    return {"name": "Palisade", "description": description, "subject": subject, "objective": f"Find {subject}."}


@pytest.mark.parametrize("description", [
    "A wall mount for technicians installing acoustic panels in offices.",
    "Billing support for consultants who offer acoustic panel installation to clients.",
    "Training materials for contractors on installing acoustic panels in classrooms.",
    "A diagnostic dongle for use in acoustic panel installation rigs.",
    "A fastener pack for a separate acoustic panel installation frame.",
])
def test_a_customer_or_host_does_not_supply_the_primary_offering(description):
    from app.agent.membership import evaluate

    row = _request("acoustic panel installation services", description)
    assert evaluate([row], use_installed=False)[0]["prediction"] == "nonmatch"


@pytest.mark.parametrize("description", [
    "A wall mount for technicians installing acoustic panels in offices.",
    "A wall mount for a separate acoustic panel.",
    "A wall mount that works with a separate acoustic panel.",
])
def test_reverse_objective_can_still_review_the_named_item(description):
    from app.agent.membership import Review, prepare

    review = prepare(_request("wall mounts", description))
    assert isinstance(review, Review) or review["prediction"] == "match"


@pytest.mark.parametrize("description", [
    "A compact telescope works with eyepieces sold separately.",
    "This compact telescope connects to optional sensor packs.",
    "Our compact telescope fits on the supplied tripod.",
])
def test_compatibility_after_the_primary_subject_does_not_swap_the_parts(description):
    from app.agent.membership import Review, prepare

    review = prepare(_request("compact telescopes", description))
    assert isinstance(review, Review) or review["prediction"] == "match"


def test_a_second_independent_offer_does_not_veto_the_requested_product():
    from app.agent.membership import evaluate

    row = _request(
        "acoustic panels",
        "A wall mount for technicians installing acoustic panels in offices. We also supply acoustic panels.",
    )
    assert evaluate([row], use_installed=False)[0]["prediction"] == "match"


def test_a_missing_recipient_detail_cannot_be_supplied_by_a_promise_to_answer_later():
    from app.agent.membership import evaluate

    row = _request("swimming lessons for toddlers", "Group swim tuition. Ask our coordinator about age requirements.")
    result, = evaluate([row], model=object())
    assert result["prediction"] == "unknown"


def test_a_present_service_triggered_at_the_buyers_request_can_be_reviewed():
    from app.agent.membership import Review, prepare

    item = _request("street furniture repair", "Our maintenance crews offer bench repairs on request.")
    assert isinstance(prepare(item), Review)
    for unavailable in [
        "Bench repair upon request, subject to approval.",
        "The status of bench repair is available on request.",
        "Our maintenance crews may offer bench repairs on request.",
    ]:
        assert prepare(_request(item["subject"], unavailable))["prediction"] == "unknown"


class IndependentConditions:
    def __init__(self, missing=None):
        self.calls = []
        self.missing = missing

    def score(self, premise, hypothesis, asset=None):
        self.calls.append((premise, hypothesis))
        if self.missing and self.missing in hypothesis and hypothesis.startswith(("It is", "This can")):
            return (.02, .01, .97) if asset else .03
        return (.01, .98, .01) if asset else .99


@pytest.mark.parametrize("missing", [None, "without", "near"])
def test_negative_and_locative_constraints_receive_independent_support(missing):
    from app.agent.membership import evaluate

    item = _request("exhibitions without a fee near the river", "Free entry to the rotating art displays at the quay.")
    model = IndependentConditions(missing)
    result, = evaluate([item], model=model)
    assert result["prediction"] == ("unknown" if missing else "match")
    assert len(model.calls) == 8
    first, second = model.calls[-2:]
    assert first[0] == second[0] == item["description"]
    assert "without a fee" in first[1] and "near" not in first[1]
    assert "near the river" in second[1] and "fee" not in second[1]


@pytest.mark.parametrize("text", [
    "An admission fee is required for every exhibition.",
    "Exhibitions require a fee.",
    "Exhibitions are available only with a fee.",
])
def test_a_declared_requirement_is_incompatible_with_an_exclusion(text):
    from app.agent.membership import evaluate

    row = _request("exhibitions without a fee", text)
    result, = evaluate([row], model=object())
    assert result["prediction"] == "nonmatch"


def test_a_negation_does_not_allow_the_opposite_claim():
    from app.agent.membership import evaluate

    item = _request("non-reflective signs", "This is a reflective sign.")
    result, = evaluate([item], model=object())
    assert result["prediction"] != "match"


def test_a_request_outside_the_condition_budget_is_unresolved():
    from app.agent.membership import evaluate

    item = _request("exhibitions for volunteers without a fee near the river", "Art displays for families.")
    result, = evaluate([item], model=object())
    assert result["prediction"] == "unknown"


@pytest.mark.parametrize("subject", [
    "theaters that seat families",
    "a tailor who visits customers",
    "libraries with accessible entrances",
    "artists I can commission",
])
def test_inner_heads_do_not_change_the_number_or_article_of_the_object(subject):
    from app.agent.membership import role_claim

    claim = role_claim(subject.casefold())
    assert "a a " not in claim
    assert claim.split()[-2].rstrip(".") == subject.split()[-1]


@pytest.mark.parametrize("tail", ["for children without a fee", "without a fee for children"])
def test_external_constraints_work_in_either_order(tail):
    from app.agent.membership import evaluate

    item = _request("exhibitions", "Our exhibit welcomes children.")
    item["objective"] = f"Find exhibitions {tail}."
    model = IndependentConditions("without")
    result, = evaluate([item], model=model)
    assert result["prediction"] == "unknown"
    assert [h for _, h in model.calls[-2:]] == [
        "This can be used without a fee.", "This offering is intended for children.",
    ]


@pytest.mark.parametrize("subject, expected", [
    ("continuous coating systems", "a continuous coating system"),
    ("porous paving materials", "a porous paving material"),
    ("axis tracking devices", "an axis tracking device"),
    ("wireless charging docks", "a wireless charging dock"),
    ("shops offering local deliveries", "shops offering local deliveries"),
])
def test_an_adjective_ending_in_s_does_not_open_a_relative_clause(subject, expected):
    from app.agent.membership import role_claim

    assert role_claim(subject) == f"This listing is for {expected} itself."


def test_an_interface_into_another_system_does_not_prove_ownership():
    from app.agent.membership import evaluate

    row = _request("layout design software", "A font pack that loads into popular layout design applications.")
    assert evaluate([row], use_installed=False)[0]["prediction"] == "nonmatch"


@pytest.mark.parametrize("description", [
    "First solar concentrator released in 2003. Explore our newer equipment at the showroom.",
    "An extension for solar concentrators was proposed. The concentrator is on our roadmap.",
])
def test_stale_or_proposed_offers_cannot_become_positive_by_topic_similarity(description):
    from app.agent.membership import evaluate

    row = _request("solar concentrators", description)
    assert evaluate([row], model=IndependentConditions())[0]["prediction"] != "match"


def test_a_date_does_not_cancel_a_separately_supported_current_offer():
    from app.agent.membership import evaluate

    row = _request("solar concentrators", "We opened in 2003. We offer solar concentrators.")
    assert evaluate([row], use_installed=False)[0]["prediction"] == "match"


def test_a_distance_alone_cannot_pin_down_a_qualitative_proximity_requirement():
    from app.agent.membership import evaluate

    row = _request("restaurants near the beach", "We serve dinner at a restaurant 35 km from the beach.")
    result, = evaluate([row], model=IndependentConditions())
    assert result["prediction"] != "match"
