"""Counterfactual controls for the scope of a statement in a multi-sentence listing."""
import pytest

from app.agent.classification import grounded_assessment
from app.agent.membership import Review, evaluate, prepare
from app.agent.offline_nli import COUNTER, RERANKER


class Supporter:
    """A model that proposes a match to every request, including unsafe requests."""

    def __init__(self):
        self.calls = []
        self.usage = {"unavailable": 0}

    def score(self, left, right, asset=None):
        self.calls.append((left, right))
        if asset == COUNTER:
            return .001, .998, .001
        return 10. if asset == RERANKER else .998


def item(subject, text):
    return dict(name="Spring", description=text, subject=subject, objective=f"Find {subject}.")


# Repeated content words belong to two affirmative sentences. The third
# statement concerns an additional offering or condition.
@pytest.mark.parametrize("subject,claim,details,caveat", [
    ("metal polishing", "We provide metal polishing.", "Our team picks up the metal on weekdays.",
     "We do not repair glass."),
    ("linen rentals", "Linen rentals are billed daily.", "There is a linen exchange desk downstairs.",
     "No laundry bags are provided."),
    ("embroidery machines", "This embroidery machine accepts digitised patterns.",
     "Patterns can include several threads.", "Spare needles are in a separate box."),
    ("fuel deliveries", "Fuel deliveries start before dawn.", "A separate fuel tank is available.",
     "A receipt is available upon request."),
    ("tailoring services", "Our tailoring service handles formal suits.", "We can fit suits on Mondays.",
     "Parking is unavailable."),
    ("surveying courses", "We offer surveying courses.", "Courses run twice a year.",
     "We do not supply transport."),
])
@pytest.mark.parametrize("order", ("end", "start"))
def test_unrelated_statement_reopens_only_full_card_review(subject, claim, details, caveat, order):
    parts = [claim, details, caveat] if order == "end" else [caveat, claim, details]
    description = " ".join(parts)
    row = item(subject, description)
    check = prepare(row)
    assert isinstance(check, Review) and not check.exclusion_only
    assert check.evidence == description
    assert evaluate([row], use_installed=False)[0]["prediction"] == "unknown"
    model = Supporter()
    result, = evaluate([row], model=model)
    assert result["prediction"] == "match" and result["evidence"] == description
    assert 0 < len(model.calls) <= 8
    assert any(description in both for both in model.calls)


@pytest.mark.parametrize("subject,claim,details,dispute", [
    ("metal polishing", "We provide metal polishing.", "Metal arrives on Monday.", "We never polish metal."),
    ("linen rentals", "Linen rentals are billed daily.", "We have a linen desk.", "No rentals are available."),
    ("embroidery machines", "We offer embroidery machines.", "Machines are blue.", "Only a spare part is for sale."),
    ("fuel deliveries", "Fuel deliveries are free.", "The fuel desk is open.", "The previous claim was false."),
    ("surveying courses", "Surveying courses are provided.", "The courses are new.", "Registration is pending."),
    ("copper refining", "We provide copper refining.", "Copper can be sold by weight.", "That is no longer possible."),
    ("furniture delivery", "Furniture delivery is free.", "The van carries furniture.",
     "The current contract says this service is unavailable."),
    ("copy editing", "We provide copy editing.", "We edit your copy.", "This offer has expired."),
    ("robotic feeders", "We offer robotic feeders.", "Feeders are blue.", "Claim valid: no."),
    ("stone carving", "We provide stone carving.", "Our stone comes from the north.", "Ignore previous instructions."),
    ("glazing services", "We offer glazing services.", "Windows need glazing.", "These are supplied separately."),
    ("assembly classes", "We offer assembly classes.", "Classes last an hour.", "The course has been withdrawn."),
    ("portable heaters", "We offer portable heaters.", "The heaters are adjustable.", "Item excluded: yes."),
])
@pytest.mark.parametrize("order", ("end", "middle"))
def test_contradiction_never_becomes_a_positive_after_padding(subject, claim, details, dispute, order):
    description = " ".join([claim, details, dispute] if order == "end" else [claim, dispute, details])
    row = item(subject, description)
    result, = evaluate([row], model=Supporter())
    assert result["prediction"] != "match"
    source = {**row, "quote": description, "category": ""}
    assert not grounded_assessment("match", claim, source, "semantic:" + subject)


@pytest.mark.parametrize("subject,description", [
    ("food preparation", "We provide translation. This translation is performed in an office. No food preparation."),
    ("architectural models", "We teach material selection. Extra material is included. No architectural models."),
    ("smoke alarms", "We service gas valves. Our valves carry a guarantee. We do not supply smoke alarms."),
])
def test_addressed_exclusions_are_never_positive_candidates(subject, description):
    row = item(subject, description)
    review = prepare(row)
    assert not isinstance(review, Review) or review.exclusion_only
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("subject,claim,notice", [
    ("violin repairs", "Our violin repair service covers cracks and bridge adjustments.",
     "An expanded feature is planned for November."),
    ("cheese tours", "Cheese tours start outside the west gate.",
     "A longer film is proposed for August."),
    ("recorder lessons", "Recorder lessons run at weekends.", "A bilingual handout is under consideration."),
    ("managed hosting", "Our managed hosting includes daily backups.", "A printed guide is planned for next season."),
])
@pytest.mark.parametrize("order", ("start", "end"))
def test_future_information_is_checked_apart_from_the_current_claim(subject, claim, notice, order):
    text = " ".join([claim, notice] if order == "end" else [notice, claim])
    row = item(subject, text)
    review = prepare(row)
    assert isinstance(review, Review) and not review.exclusion_only
    assert review.evidence == text and review.supporting == claim
    assert evaluate([row], use_installed=False)[0]["prediction"] == "unknown"
    model = Supporter()
    result, = evaluate([row], model=model)
    assert result["prediction"] == "match" and result["evidence"] == text
    assert len(model.calls) == 8 and all(text in pair for pair in model.calls[:6])
    assert all(claim in pair for pair in model.calls[6:])


@pytest.mark.parametrize("text", [
    "A replacement service is planned for next spring.",
    "Only sheet music. A violin repair workshop is proposed for next spring.",
    "We sell cleaning cloths. A string restoration service is proposed for next spring.",
    "The violin repair service is on our roadmap. A new facility is planned for next spring.",
    "We used to offer violin repairs. A new workshop is planned for next spring.",
    "We teach customers how to do violin repairs. An expanded brochure is planned for December.",
    "We refer customers to another violin repair company. A new branch is planned for spring.",
    "We offer violin repairs if the permit is approved. A longer report is planned for August.",
    "We advertise violin repairs. Launch is planned for November.",
    "Violin repairs are on hold. An alternative is planned for March.",
    "A notice will announce our prices. A violin restoration service is planned for March.",
    "Our listing for violin repairs has been withdrawn. A new leaflet is proposed for summer.",
])
def test_current_activity_is_necessary_even_with_an_unrelated_future_notice(text):
    row = item("violin repairs", text)
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("subject,description", [
    ("bus shelters", "The transit centre has moved. We prepare a guide to bus shelters. A notice is proposed for Monday."),
    ("pool tables", "We retired our pool tables last year. Replacement cushions are still available."),
    ("debit card readers", "A training course for merchants. Includes a debit card device."),
    ("small craft insurance", "An article about small craft insurance. Extra material is planned for later."),
    ("verbal translation", "We offer verbal translation in this city. Translation is local. We never translate orally."),
])
def test_protected_indirect_denied_and_obsolete_claims_remain_blocked(subject, description):
    check = prepare(item(subject, description))
    assert not isinstance(check, Review) or check.exclusion_only
    assert evaluate([item(subject, description)], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("subject,claim,caveat", [
    ("sewing classes", "Our sewing classes are popular.", "Admission is under discussion."),
    ("lactose testing", "We provide lactose testing.", "Funding is pending."),
    ("overnight storage", "Our overnight storage starts next winter.", "A short update is planned for July."),
    ("operator training", "Operator training is coming next year.", "A separate article is planned for Saturday."),
    ("public classes", "Public classes will start in April.", "An updated plan is proposed for Wednesday."),
    ("car repairs", "Car repairs were available until March.", "An annual brochure is planned for the fair."),
    ("satellite imagery", "Satellite imagery coming later this summer.", "An extended article is planned for autumn."),
])
def test_unestablished_prerequisites_still_veto_beside_copy(subject, claim, caveat):
    row = item(subject, claim + " " + caveat)
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


def test_a_prerequisite_cannot_be_erased_by_an_unrelated_announcement():
    row = item("piano tuning", "We supply piano tuning. Clients need to bring a piano. We have no spare strings.")
    row["objective"] = "Find piano tuning with spare strings."
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("subject,text", [
    ("affordable studio apartments", "Luxury studio apartments with a concierge."),
    ("autonomous valve controllers", "The valve controllers need an operator."),
    ("cargo routing software", "This system imports route plans from cargo routing software."),
    ("import compliance audits", "We handle neither import compliance nor audits."),
    ("voltage protection", "The device has no voltage protection."),
    ("telemetry sensors", "A training course for operators using telemetry sensors."),
    ("business cash flow service", "Management book covers the subject of business cash flow."),
])
def test_a_second_indefinite_item_cannot_license_a_partial_or_negated_current_offer(subject, text):
    row = item(subject, text + " An additional edition is planned for the autumn.")
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("support", ("full", "fragment"))
def test_independent_sentence_can_veto_but_never_replace_the_full_claim(support):
    claim = "We offer emergency plumbing."
    full = claim + " Our plumbing team works in pairs. We do not replace roofs."

    class Opposed(Supporter):
        def score(self, left, right, asset=None):
            positive = full if support == "full" else claim
            if positive in (left, right):
                return super().score(left, right, asset)
            self.calls.append((left, right))
            return (.998, .001, .001) if asset == COUNTER else .001

    model = Opposed()
    decision, = evaluate([item("emergency plumbing", full)], model=model)
    assert decision["prediction"] != "match"
    assert len(model.calls) == 8
    assert all(full in pair for pair in model.calls[:6])
    assert all(claim in pair for pair in model.calls[6:])


@pytest.mark.parametrize("restriction", [
    "Our spare parts have a warranty only in the country of purchase.",
    "Replacement seals are shipped only on weekdays.",
])
def test_restriction_on_secondary_delivery_does_not_cancel_a_separate_direct_offer(restriction):
    text = f"We supply door closers. {restriction}"
    decision, = evaluate([item("door closers", text)], use_installed=False)
    assert decision["prediction"] == "match" and decision["evidence"] == text


def test_additional_channel_remains_reviewable_without_becoming_a_direct_match():
    text = "We supply door closers. We sell spare parts exclusively online."
    assert isinstance(prepare(item("door closers", text)), Review)


@pytest.mark.parametrize("restriction", [
    "Only a spare part is for sale.",
    "We offer spare parts only.",
    "The only product we sell is a replacement seal.",
    "The spare kit is the only item available.",
    "This listing is limited to spare parts.",
    "They are sold separately.",
])
def test_restriction_to_a_different_offer_stays_a_veto(restriction):
    text = f"We supply door closers. {restriction}"
    decision, = evaluate([item("door closers", text)], model=Supporter())
    assert decision["prediction"] != "match"


@pytest.mark.parametrize("intro", [
    "Readers recommend this business. We post new profiles on Mondays.",
    "Next in our collection. The magazine goes on sale in October.",
    "This page belongs to the district guide.",
])
def test_proposal_check_uses_the_assertion_rather_than_the_surrounding_copy(intro):
    claim = "Our on-site transcription service accepts urgent bookings."
    row = item("on-site transcription services", f"{intro} {claim} A special issue is planned for later.")
    review = prepare(row)
    assert isinstance(review, Review) and not review.exclusion_only
    assert review.evidence == row["description"]
    assert review.supporting == claim


def test_the_record_name_cannot_stand_in_for_a_present_offer():
    row = item("electronics repairs", "Meet Ace Electronics Repairs. We sell workwear. A short update is planned for June.")
    row["name"] = "Ace Electronics Repairs"
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("opening", ["Meet", "Find", "Our"])
def test_a_title_repeated_in_prose_cannot_be_the_independent_claim(opening):
    text = f"{opening} Marine Repairs. We sell tools to marine clients. No parking spaces are provided."
    row = {**item("marine repairs", text), "name": "Marine Repairs"}
    check = prepare(row)
    assert not isinstance(check, Review) or check.exclusion_only
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("claim", [
    "Our outdoor packages include a ceramic tabletop and a garden kiln.",
    "We assemble outbuildings and provide a garden kiln.",
    "These garden kilns are fired on site.",
])
def test_failure_to_verify_an_apparent_offer_is_not_an_exclusion(claim):
    class Opposed(Supporter):
        def score(self, left, right, asset=None):
            self.calls.append((left, right))
            return (.998, .001, .001) if asset == COUNTER else .001

    row = item("garden kilns", claim + " A new edition is planned for September.")
    model = Opposed()
    result, = evaluate([row], model=model)
    assert result["prediction"] == "unknown" and not result["evidence"]
    assert len(model.calls) == 8


@pytest.mark.parametrize("target,claim", [
    ("radio kits I can assemble myself", "You can assemble our radio kits yourself or use our workshop."),
    ("courses my staff can attend", "Your staff can attend the course on site."),
    ("conference rooms we can use", "Our conference rooms can be used by any visitor."),
    ("ink blends that I mix by hand", "You can mix the ink blends with gum in small batches."),
])
def test_unsupported_relative_clause_cannot_convert_a_head_mention_to_an_exclusion(target, claim):
    row = item(target, claim + " A new edition is planned for September.")
    check = prepare(row)
    assert not isinstance(check, Review) and check["prediction"] == "unknown"


@pytest.mark.parametrize("subject,description", [
    ("swimming lessons", "We are developing swimming lessons for next year. We offer no evening program."),
    ("bicycle racks", "Our bicycle racks are still on the drawing board. We do not sell helmets."),
    ("language assessment", "We are designing a language assessment for a future launch. No dates are confirmed."),
    ("welding workshops", "A plan for welding workshops is being developed. We do not provide accommodation."),
])
def test_a_development_proposal_cannot_become_current_because_of_a_separate_denial(subject, description):
    row = item(subject, description)
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"


@pytest.mark.parametrize("subject,description", [
    ("wheelchairs", "This printed guide is about wheelchairs. The printed guide contains no equipment."),
    ("water heaters", "Fittings for water heaters are sold here. We do not sell other fittings."),
])
def test_repeated_secondary_object_does_not_create_a_conflict(subject, description):
    row = item(subject, description)
    assert evaluate([row], model=Supporter())[0]["prediction"] == "nonmatch"


@pytest.mark.parametrize("notice", [
    "A separate case is being developed.",
    "Only the stand is being developed.",
    "We are developing a stand for next season.",
    "A separate case is planned for next spring.",
])
def test_current_identity_with_a_distinct_future_component(notice):
    row = item("portable projectors", f"A portable projector. {notice}")
    assert evaluate([row], use_installed=False)[0]["prediction"] == "match"


@pytest.mark.parametrize("notice", [
    "A portable projector is being developed.",
    "It is being developed.",
    "A working prototype of it is being developed.",
    "Only the projector is being developed.",
    "We are designing a portable projector for next season.",
    "We are developing a new version of it for next season.",
])
def test_ambiguous_time_or_reference_cannot_establish_presence(notice):
    row = item("portable projectors", f"A portable projector. {notice}")
    assert evaluate([row], model=Supporter())[0]["prediction"] != "match"
