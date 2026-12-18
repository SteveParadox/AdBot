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


@pytest.mark.parametrize("subject", ["a contractor to paint doors for me", "somebody to paint doors for us"])
def test_commissioned_work_requires_a_provider_actor(subject):
    from app.agent.membership import evaluate

    row = _request(subject, "Send us your dimensions. Our crew prepares, primes and paints the doors.")
    model = IndependentConditions()
    result, = evaluate([row], model=model)
    assert result["prediction"] == "match"
    assert model.calls[-1][1] == "They perform the work for a customer."


def test_self_service_cannot_satisfy_a_commission_by_topic_alone():
    from app.agent.membership import evaluate

    class ActorCheck(IndependentConditions):
        def score(self, premise, hypothesis, asset=None):
            if hypothesis == "They perform the work for a customer.":
                return (.99, .005, .005)
            return super().score(premise, hypothesis, asset)

    row = _request("a contractor to paint doors for me", "A kit for people to paint their doors themselves.")
    assert evaluate([row], model=ActorCheck())[0]["prediction"] != "match"


def test_personal_eligibility_is_distinct_from_a_commission():
    from app.agent.membership import evaluate

    row = _request("season passes for me", "A pass for visitors aged under twenty.")
    model = IndependentConditions()
    evaluate([row], model=model)
    assert model.calls[-1][1] == "This offering is intended for me."


def test_uncorroborated_recipient_does_not_disprove_the_declared_base_class():
    from app.agent.membership import evaluate

    class UnknownRecipient:
        def score(self, premise, hypothesis, asset=None):
            if hypothesis.startswith("This offering is intended for"):
                return (.02, .01, .97) if asset else .01
            return (.99, .005, .005) if asset else .01

    row = _request("dance lessons for seniors", "Dance lessons held twice a week in the basement.")
    result, = evaluate([row], model=UnknownRecipient())
    assert result["prediction"] == "unknown"
    denied = _request(row["subject"], "Dance lessons. Seniors are not eligible.")
    assert evaluate([denied], model=UnknownRecipient())[0]["prediction"] == "nonmatch"


@pytest.mark.parametrize("subject, description, principal", [
    ("weather balloon launchers", "Cleaning fluid for weather balloons.", "Cleaning fluid"),
    ("financial audit services", "A secure terminal, designed for use in audit offices.", "A secure terminal"),
])
def test_an_oblique_topic_requires_evidence_about_the_offering(subject, description, principal):
    from app.agent.membership import evaluate

    class TopicOnly(IndependentConditions):
        def score(self, premise, hypothesis, asset=None):
            if premise == principal:
                self.calls.append((premise, hypothesis))
                return .01
            return super().score(premise, hypothesis, asset)

    model = TopicOnly()
    result, = evaluate([_request(subject, description)], model=model)
    assert result["prediction"] != "match"
    assert len(model.calls) == 8
    assert all(description in query for query in model.calls[:6])
    assert all(query[0] == principal for query in model.calls[6:])


@pytest.mark.parametrize("description", [
    "A handheld reader for recognizing handwritten notes.",
    "A roll of labels for notes. We also supply automatic handwriting recognition software.",
])
def test_a_function_or_independent_offer_keeps_its_support(description):
    from app.agent.membership import evaluate

    item = _request("handwritten note recognition software", description)
    result, = evaluate([item], model=IndependentConditions())
    assert result["prediction"] == "match"


class RejectOffering:
    def __init__(self):
        self.calls = []

    def score(self, premise, hypothesis, asset=None):
        self.calls.append((premise, hypothesis))
        return (.97, .01, .02) if asset else .01


@pytest.mark.parametrize("description", [
    "Deep cleaning is on the roadmap, but our current crew only removes rubbish.",
    "We offer rubbish collection. Deep office cleaning is planned for later this year.",
    "A deep cleaning service is under consideration. At present we only collect rubbish.",
])
def test_a_proposal_cannot_prevent_independent_rejection_of_a_different_current_activity(description):
    from app.agent.membership import evaluate

    row = _request("deep cleaning services", description)
    model = RejectOffering()
    result, = evaluate([row], model=model)
    assert result["prediction"] == "nonmatch"
    assert len(model.calls) == 6
    assert all(description in query for query in model.calls)


@pytest.mark.parametrize("subject", ["deep cleaning services", "deep cleaning services for families"])
def test_the_proposed_activity_alone_cannot_authorize_a_positive_decision(subject):
    from app.agent.membership import evaluate

    description = "We provide waste disposal. Deep cleaning services for families are planned for next season."
    result, = evaluate([_request(subject, description)], model=IndependentConditions())
    assert result["prediction"] == "unknown"


@pytest.mark.parametrize("description", [
    "Our first commercial washer was launched in 1999. Explore our latest collection.",
    "Self-service washers are on the roadmap. We might offer dryers later.",
    "A commercial washer is under consideration. A second product is on the roadmap.",
])
def test_no_current_business_cannot_support_a_definite_judgment(description):
    from app.agent.membership import evaluate

    result, = evaluate([_request("commercial dryers", description)], model=object())
    assert result["prediction"] == "unknown"


def test_an_independent_active_offer_survives_a_related_proposal():
    from app.agent.membership import evaluate

    item = _request("deep cleaning services", "We provide deep cleaning services. Weekly cleaning is under consideration.")
    result, = evaluate([item], use_installed=False)
    assert result["prediction"] == "match"


@pytest.mark.parametrize("description", [
    "Deep cleaning services are planned for next winter. Our customers also ask about deep cleaning services.",
    "Deep cleaning services are under consideration. We offer equipment for deep cleaning services.",
    "We offer equipment today. Intensive washing is planned for next winter.",
])
def test_a_second_mention_or_different_wording_does_not_confirm_a_proposal(description):
    from app.agent.membership import evaluate

    result, = evaluate([_request("deep cleaning services", description)], model=IndependentConditions())
    assert result["prediction"] != "match"
