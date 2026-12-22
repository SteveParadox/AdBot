"""Counterevidence must remain binding when a second signal favors relevance."""
import itertools

import pytest

from app.agent import membership
from app.agent.offline_nli import COUNTER, RERANKER
from app.agent.qualifiers import qualified_text


class Model:
    usage = {"unavailable": 0}

    def __init__(self, activity=.05, contradiction=.1, focus=.05):
        self.activity = activity
        self.calls = []
        neutral = 1. - contradiction
        self.relations = iter([(contradiction, neutral * .1, neutral * .9)] * 2 + [(.05, focus, .95 - focus)] * 2)

    def score(self, left, right, asset=None):
        self.calls.append(asset)
        if asset == COUNTER:
            return next(self.relations)
        return 2. if asset == RERANKER else self.activity


def decision(text, model=None, *, subject="electric motor repairs", name="North Works", **options):
    row = {"id": "item", "name": name, "subject": subject, "objective": f"Find {subject}.",
           "description": text, **options}
    answer, = membership.evaluate([row], model=model, use_installed=False)
    if model is not None:
        assert len(model.calls) <= 8
    return answer


@pytest.mark.parametrize(("name", "subject", "base", "comment"), [
    ("North Works", "electric motor repairs", "We sell copper.",
     "A regional committee honoured North Works at the annual festival."),
    ("Green Bay", "evening drawing lessons", "We sell paper.",
     "Residents spoke about Green Bay at a local meeting last week."),
    ("Lake Road", "rental apartments", "We sell paint.",
     "The civic society voted for Lake Road during the last summer parade."),
])
@pytest.mark.parametrize("prepend", [False, True])
def test_unrelated_mentions_cannot_supply_a_rerankers_support(name, subject, base, comment, prepend):
    longer = f"{comment} {base}" if prepend else f"{base} {comment}"
    for args in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8)):
        probe = Model(*args)
        prior = decision(base, Model(*args), name=name, subject=subject)
        result = decision(longer, probe, name=name, subject=subject)
        if prior["prediction"] != "match":
            assert result["prediction"] != "match", (args, result["method"])


@pytest.mark.parametrize(("subject", "activity", "extra"), [
    ("needlework classes", "We sell thread.",
     "The council offers free parking at its nearby municipal lot during the festival."),
    ("repair workshops", "We offer paint.",
     "The annual newsletter offers several recipes donated by readers each spring."),
    ("studio rentals", "We supply tiles.",
     "Our local newsletter includes a greeting from the mayor each week."),
    ("recovery services", "North Works provides tape.",
     "The venue provides free admission for volunteers throughout the summer season."),
])
@pytest.mark.parametrize("before", [True, False])
def test_another_actors_offer_cannot_raise_confidence(subject, activity, extra, before):
    text = " ".join((extra, activity) if before else (activity, extra))
    for args in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8)):
        prior = decision(activity, Model(*args), subject=subject)
        result = decision(text, Model(*args), subject=subject)
        if prior["prediction"] != "match":
            assert result["prediction"] != "match", (args, result["method"])


@pytest.mark.parametrize("objection", [
    "The two accounts have yet to be reconciled.",
    "The supplier has not reconciled these statements.",
    "Neither office has resolved the discrepancy.",
    "The current descriptions contradict each other.",
    "The statements remain inconsistent.",
    "These descriptions are still in conflict.",
    "We have yet to reconcile our claims.",
    "The discrepancy remains unresolved.",
])
def test_direct_or_model_decisions_cannot_settle_an_explicit_open_conflict(objection):
    text = "We offer electric motor repairs. " + objection
    assert qualified_text(text, "electric motor repairs") is None
    assert decision(text, Model(1.))["prediction"] == "unknown"
    literal = decision(text, label="electric motor repairs", operation="exact_label",
                       requested_label="electric motor repairs")
    assert literal["prediction"] == "match"


@pytest.mark.parametrize("statement", [
    "The current descriptions do not contradict each other.",
    "We have resolved the discrepancy.",
    "We reconcile the accounts every Friday.",
    "The committee has yet to reconcile travel payments.",
    "No discrepancy remains unresolved.",
    "The current statements about staffing remain inconsistent.",
    "Both editions are now consistent.",
])
def test_resolved_or_unrelated_sources_do_not_create_spurious_disputes(statement):
    text = "We offer electric motor repairs. " + statement
    assert qualified_text(text, "electric motor repairs") == text


@pytest.mark.parametrize("comment", [
    "A committee gave North Works the local community prize in March.",
    "A committee voted for North Works last year. Another jury voted for North Works in May.",
    "Our building opens every day during the summer holidays.",
    "A volunteer maintains this list and reviews the entries each week.",
    "The board thanked the company for its support at the annual event.",
    "The town recognised North Works at an event. The hall had timber floors.",
])
@pytest.mark.parametrize("name", ["North Works", ""])
@pytest.mark.parametrize("prepend", [True, False])
def test_metadata_cannot_lengthen_an_unrelated_sellers_offer(comment, name, prepend):
    activity = "We sell copper."
    text = " ".join((comment, activity) if prepend else (activity, comment))
    for strength, against, focus in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8)):
        prior = decision(activity, Model(strength, against, focus), name=name)
        received = decision(text, Model(strength, against, focus), name=name)
        if prior["prediction"] != "match":
            assert received["prediction"] != "match", (strength, against, focus, received)


@pytest.mark.parametrize("objection", [
    "Our current statements contradict each other regarding whether we offer the repairs.",
    "The reports contradict one another about whether the service is provided.",
    "The accounts disagree on whether the advertised offer is available.",
    "The two versions are still in conflict over the availability of this service.",
    "The assertions are inconsistent as to whether it is available.",
    "These two statements of the availability of this offer contradict each other.",
    "The reports about electric motors remain inconsistent.",
    "The accounts concerning motor repairs have not been reconciled.",
    "Nobody has resolved the discrepancy about our offering.",
    "No one has resolved the disagreement regarding North Works.",
    "The current claims are incompatible on whether we actually do repairs.",
    "The accounts disagree about parking. Our reports disagree concerning this service.",
])
@pytest.mark.parametrize("before", [True, False])
def test_an_unresolved_topic_attached_to_the_same_assertion_blocks_acceptance(objection, before):
    main = "We offer electric motor repairs."
    text = " ".join((objection, main) if before else (main, objection))
    assert qualified_text(text, "electric motor repairs", name="North Works") is None
    assert decision(text, Model(1.))["prediction"] == "unknown"
    tag = decision(text, operation="exact_tag", tags=["electric motor repairs"], requested_label="electric motor repairs")
    assert tag["prediction"] == "match"


@pytest.mark.parametrize("statement", [
    "The current descriptions do not contradict each other.",
    "The two reports do not disagree.",
    "The statements disagree over parking.",
    "The two statements about staffing remain inconsistent.",
    "The claims contradict one another about whether our warehouse has a canteen.",
    "The two accounts describe train schedules.",
    "Nobody has resolved the disagreement regarding travel reimbursement.",
])
def test_a_dispute_elsewhere_does_not_veto_an_explicit_offer(statement):
    text = "We offer electric motor repairs. " + statement
    assert qualified_text(text, "electric motor repairs") == text
    assert decision(text)["prediction"] == "match"


@pytest.mark.parametrize("text", [
    "We offer electric motor repairs. The reports do not agree on this service.",
    "We offer electric motor repairs. Our reports do not contradict each other. We do not offer repairs.",
    "We offer electric motor repairs. The two statements do not contradict each other about our withdrawal.",
    "We do not offer electric motor repairs. The reports do not disagree.",
])
def test_negation_of_a_dispute_cannot_establish_a_positive_by_itself(text):
    assert decision(text)["prediction"] != "match"


@pytest.mark.parametrize(("topic", "outcome"), [
    ("availability of our service", "unknown"),
    ("whether we can perform motor repairs", "unknown"),
    ("the correct parking zone", "match"),
    ("office opening hours", "match"),
])
@pytest.mark.parametrize("syntax", [
    "The two claims disagree regarding {topic}.",
    "The statements about {topic} are inconsistent.",
    "Concerning {topic}, the reports contradict each other.",
    "Regarding {topic}, our two claims disagree.",
])
def test_changing_dispute_topic_position_preserves_scope(topic, outcome, syntax):
    text = "We offer electric motor repairs. " + syntax.format(topic=topic)
    assert decision(text)["prediction"] == outcome


@pytest.mark.parametrize(("subject", "topic", "expected"), [
    ("commercial kitchen inspections", "whether we actually carry out the work", "unknown"),
    ("driving lessons", "whether such work is available", "unknown"),
    ("private consultations", "whether this kind of service is still available", "unknown"),
    ("night deliveries", "whether we still perform that task", "unknown"),
    ("metal casting", "whether the art work is on display", "match"),
    ("architectural services", "whether gardening work has begun", "match"),
    ("electric motor repairs", "whether we do so", "unknown"),
    ("evening language courses", "whether we actually provide them", "unknown"),
    ("wooden dining tables", "whether this is accurate", "unknown"),
    ("solar panel installations", "whether that is still true", "unknown"),
    ("rail season tickets", "whether these are offered", "unknown"),
    ("public accountancy services", "whether we still do", "unknown"),
    ("used sewing machines", "whether we sell any", "unknown"),
    ("residential plumbing services", "whether the statement remains valid", "unknown"),
    ("office space rentals", "whether it can still be booked", "unknown"),
    ("green waste collections", "green paint on the building", "match"),
    ("electric motor repairs", "electric vehicle parking", "match"),
    ("wooden dining tables", "wooden spoons in the canteen", "match"),
    ("home nursing positions", "home delivery of uniforms", "match"),
    ("portable power tools", "whether portable cabins have seating", "match"),
    ("used audio components", "used furniture on the premises", "match"),
    ("residential plumbing services", "services", "unknown"),
    ("electronic circuit boards", "electronic circuits", "unknown"),
])
@pytest.mark.parametrize("front", (True, False))
def test_disputes_follow_references_not_shared_modifiers(subject, topic, expected, front):
    note = f"Regarding {topic}, the reports disagree." if front else f"The reports disagree about {topic}."
    text = f"We offer {subject}. {note}"
    assert decision(text, subject=subject)["prediction"] == expected


@pytest.mark.parametrize(("subject","activity","background"), [
    ("writing workshops", "We stock paper.", "Our office opens early on weekdays during the winter."),
    ("carpentry lessons", "Oak for sale.", "Collection hours vary with the local schedule."),
    ("home repairs", "Tools for hire.", "A former client posted it on a neighborhood forum."),
    ("landscape planning", "We sell seeds.", "A publisher reviewed it during a recent visit to our town."),
    ("dance lessons", "We carry shoes.", "The mayor commended them at the annual meeting last May."),
])
@pytest.mark.parametrize("before", (True, False))
def test_detached_background_does_not_supply_evidence_of_a_role(subject, activity, background, before):
    combined = " ".join((background, activity) if before else (activity, background))
    for scores in itertools.product((.05, .1, .2, .4), (.05, .1, .35, .8, .9), (.05, .1, .35, .8)):
        if decision(activity, Model(*scores), subject=subject)["prediction"] != "match":
            assert decision(combined, Model(*scores), subject=subject)["prediction"] != "match"


@pytest.mark.parametrize("subject,topic", [
    ("remote instruction", "remote eligibility"),
    ("certified lumber", "certified status"),
    ("private offices", "private versus shared occupancy"),
    ("evening care", "whether this runs in the mornings"),
    ("electric tools", "battery vs petrol operation"),
    ("summer jobs", "mandatory attendance during winter"),
])
def test_dispute_with_an_unresolved_property_cannot_be_cleared_by_different_head(subject, topic):
    claim = f"We offer {subject}. Both accounts are in conflict about {topic}."
    assert decision(claim, subject=subject)["prediction"] == "unknown"


@pytest.mark.parametrize("subject,detail", [
    ("electric engine", "the energy source"),
    ("wooden cupboard", "materials"),
])
def test_bare_descriptions_cannot_resolve_an_unattributed_property(subject, detail):
    text = f"A {subject}. Both reports contradict each other about {detail}."
    assert decision(text, subject=subject)["prediction"] == "unknown"


@pytest.mark.parametrize("claim", [
    "We offer a solar charger.", "This is a solar charger.", "A solar charger. In stock.",
])
def test_unresolved_attribute_cannot_be_lost_when_identity_is_in_a_sentence(claim):
    text = claim + " Both accounts about the energy supply are in conflict."
    assert decision(text, subject="solar charger")["prediction"] == "unknown"
