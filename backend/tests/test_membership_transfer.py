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
