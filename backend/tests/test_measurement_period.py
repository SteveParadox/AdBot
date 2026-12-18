"""The same measurement must answer the requested period at all completion gates."""
from types import SimpleNamespace

import pytest

from app.agent.answer_scope import question_gaps, research_gaps
from app.agent.cardinality import quantity_request
from app.agent.claim_review import investigate
from app.agent.review_protocol import Assertion
from app.agent.routing import factual_question
from app.agent.source_scope import required_source
from app.research.coverage import coverage_gaps
from app.research.graph import Observations
from test_factual_obligations import fixture
from test_table_grounding import covered, observed


def assess(question, claim, source=None):
    claims, rows = fixture(source or claim)
    claims[0]["text"] = claim
    spec = dict(objective=question, success_criteria=[question])
    checks = [dict(criterion=question, met=True, evidence_ids=["0"])]
    decisions = [not coverage_gaps(question, [], claims, rows)] + [
        not check(spec, checks, list(rows.values()), claims) for check in (question_gaps, research_gaps)]
    assert len(set(decisions)) == 1
    return decisions[0]


SCOPE = "From 2017 to 2019, how wide was the Silver Jetty?"
SUPPORTED = "Between 2017 and 2019, the Silver Jetty was 25 metres wide."


@pytest.mark.parametrize("question", [
    SCOPE, "What was the width of Silver Jetty from 2017 to 2019?",
    "Report the width of the Silver Jetty between 2017 and 2019.",
    "From 2017 through 2019, what was the width of the Silver Jetty?",
])
@pytest.mark.parametrize("statement", [
    SUPPORTED, "The width of Silver Jetty was 25 m from 2017 to 2019.",
    "From 2017 to 2019, Silver Jetty had a width of 25 m.",
])
def test_equivalent_date_placements(question, statement):
    assert assess(question, statement)


@pytest.mark.parametrize("wrong", [
    "Silver Jetty is 25 m wide.", "Silver Jetty was 25 m wide.",
    "Silver Jetty is 25 m wide in 2017.",
    "Silver Jetty was 25 m wide in 2019.",
    "Silver Jetty was 25 m wide from 2016 to 2019.",
    "Silver Jetty was 25 m wide from 2017 to 2020.",
    "From 2017 to 2019, Silver Jetty West was 25 m wide.",
    "Between 2017 and 2019, Silver Jetty was 25 kg wide.",
    "Between 2017 and 2019, Silver Jetty was 25 m deep.",
    "From 2017 to 2019, there were repairs. Silver Jetty is 25 m wide.",
    "From 2017 to 2019, Silver Jetty was 25 m wide in 2018.",
    "From 2017 to 2019, Silver Jetty might have been 25 m wide.",
])
def test_both_proposal_and_observation_need_the_same_period_and_predicate(wrong):
    assert not assess(SCOPE, wrong)
    assert not assess(SCOPE, SUPPORTED, wrong)
    assert not assess(SCOPE, wrong, SUPPORTED)


@pytest.mark.parametrize("question,yes,no", [
    ("How tall was North Arch in 2020?", "In 2020, North Arch was 8 metres tall.", "North Arch is 8 m tall."),
    ("In 2021, how deep was Mist Pool?", "Mist Pool was 3 m deep in 2021.", "Mist Pool is 3 m deep."),
    ("As of 2024-03-07, what was the weight of Hull 42?", "Hull 42 weighed 35 kg as of 2024-03-07.",
     "Hull 42 weighed 35 kg as of 2024-03-08."),
    ("What is the height of Blue Gate?", "Blue Gate is 3 m tall.", "In 2019, Blue Gate is 3 m tall."),
    ("What was the height of Blue Gate?", "Blue Gate was 3 m tall.", "Blue Gate is 3 m tall."),
    ("What is the length of Birch 2022?", "Birch 2022 has a length of 3 m.", "In 2022, Birch has a length of 3 m."),
    ("On 2024-02-29, how much did Grey Rock weigh?", "Grey Rock weighed 20 kg on 2024-02-29.",
     "Grey Rock weighed 20 kg in 2024."),
])
def test_single_date_precision_tense_and_edition(question, yes, no):
    assert assess(question, yes)
    assert not assess(question, no)


@pytest.mark.parametrize("period", ["From 2019 to 2017", "From 2019 to 2019-04-05", "On 2023-02-29"])
def test_invalid_or_mixed_dates_are_not_grounding(period):
    assert not assess(f"{period}, how wide was Rock Bridge?", f"{period}, Rock Bridge was 3 m wide.")
    assert not assess(f"{period}, how wide was Rock Bridge?", "Rock Bridge is 3 m wide.")


def test_time_qualifier_does_not_migrate_between_questions():
    question = SCOPE + " What is the height of Grey Crane?"
    claims, rows = fixture(SUPPORTED, "Grey Crane is 40 m high.")
    assert not coverage_gaps(question, [], claims, rows)
    assert coverage_gaps(question, [], *fixture(SUPPORTED, "In 2017, Grey Crane is 40 m high."))


@pytest.mark.parametrize("prefix,suffix", [
    ("In 1870", "during 1870"),
    ("On 14 February 2020", "on 2020-02-14"),
    ("On October 6, 2023", "on 2023-10-06"),
    ("In March 2020", "in 2020-03"),
    ("During Q2 2021", "in Q2 2021"),
    ("During 2020–2022", "between 2020 and 2022"),
    ("From March 2020 through May 2021", "from 2020-03 to 2021-05"),
    ("From 2020-01-14 to 2021-04-26", "between 2020-01-14 and 2021-04-26"),
])
def test_calendar_precision_cannot_be_discarded_at_a_clause_boundary(prefix, suffix):
    question = f"{prefix}, how wide was Daisy Dam?"
    assert factual_question(question)
    assert not required_source(question)
    claim = "Daisy Dam was 50 m wide"
    statement = f"{claim} {suffix}."
    assert assess(question, statement)
    assert not assess(question, claim + ".")
    assert not assess(question, claim + " in 2019.")
    assert not assess(question, statement, claim + ".")
    assert not assess(question, statement, statement.replace("50 m", "45 m"))


@pytest.mark.parametrize("adjective", ["deep", "tall", "high", "wide"])
def test_temporal_measurement_route_never_discards_other_instructions(adjective):
    question = f"How {adjective} was Lake Station on 2020-03-08?"
    assert factual_question(question)
    assert not factual_question(question + " Then submit a form.")
    request = "Open the Channel Handbook. In May 2020, " + question.split(" on ")[0].lower() + "?"
    assert factual_question(request)
    assert required_source(request) == "the Channel Handbook"


@pytest.mark.parametrize("calendar", ["during 2018", "from 2011 to 2012", "on June 4, 2015"])
@pytest.mark.parametrize("attribution", ["according to", "as reported by", "based on"])
@pytest.mark.parametrize("source_first", [True, False])
def test_source_and_time_are_joint_requirements(calendar, attribution, source_first):
    source = attribution + " the Survey Catalogue"
    first, second = (source, calendar) if source_first else (calendar, source)
    request = f"{first}, {second}, what was the depth of Brown Lake?"
    claim = "Brown Lake was 12 metres deep"
    assert factual_question(request)
    assert required_source(request) == "the Survey Catalogue"
    assert assess(request, f"{claim} {calendar}.")
    assert not assess(request, f"{claim}.")
    assert not assess(request, f"{claim} in 1999.")
    assert not quantity_request(request)


@pytest.mark.parametrize("scope", ["In late 2015", "By the end of 2018", "Before 2016", "During winter 2020"])
def test_unresolved_calendar_modifier_must_not_be_dropped(scope):
    assert not assess(f"{scope}, how wide was Daisy Dam?", "Daisy Dam was 50 m wide.")


@pytest.mark.parametrize("question", [
    "In 2020, in 2021, how wide was Daisy Dam?",
    "From 2018 to 2020, how wide was Daisy Dam in 2021?",
])
def test_two_distinct_periods_cannot_be_filled_with_one_reading(question):
    from app.research.requirements import facets

    assert any(facet.kind == "unresolved" for facet in facets(question))
    assert not assess(question, "Daisy Dam was 50 m wide in 2021.")


@pytest.mark.parametrize("scope", ["From 2015 to 2022", "Between 2019 and 2020", "From 1890 through 1912"])
def test_year_range_never_becomes_a_minimum_record_count(scope):
    assert quantity_request(f"{scope}, what was the weight of Marble Rock?") is None
    assert quantity_request(f"{scope}, list 5 stations.") == {"minimum": 5, "maximum": None}
    assert quantity_request(f"List 5 stations {scope}.") == {"minimum": 5, "maximum": None}
    assert quantity_request(f"List {scope} applications.") == {
        "minimum": int(scope.split()[1]), "maximum": int(scope.split()[3])}


@pytest.mark.parametrize("scope,disputed", [
    ("from 2017 to 2019", True), ("from 2017 to 2018", False), ("in 2017", False),
])
def test_date_range_contradiction_index(scope, disputed):
    _, rows = fixture(SUPPORTED, f"Silver Jetty had a width of 27 m {scope}.")
    index = Observations(rows)
    assert bool(index.contrary(SUPPORTED)) == disputed
    # The second review explicitly checks rephrased observations.
    paraphrase = "Silver Jetty was 25 metres wide from 2017 to 2019."
    issues = investigate((Assertion(1, paraphrase, ("0",)),), {"0": SUPPORTED},
                         SimpleNamespace(contrary=lambda text, checkpoint: index.contrary(text)))
    assert bool(issues) == disputed


@pytest.mark.parametrize("name,good,bad", [
    ("Elevation gain", "247 m", "247 litres"),
    ("Mass loss", "4 kg", "4 m"),
    ("Power variation", "12 W", "12 ml"),
    ("Depth change", "10 cm", "10 cm/year"),
])
def test_qualified_scalars_keep_the_full_requested_label(name, good, bad):
    question = f"What is the {name} of Birch Pass?"
    field = observed(name, good, owner="Birch Pass")
    assert not covered(question, field)  # The default title identifies a different site owner.
    field["source_title"] = "Birch Pass"
    assert covered(question, field)
    assert not covered(question, dict(field, table_value=bad))
    assert not covered(question, dict(field, table_label=name.split()[0]))

