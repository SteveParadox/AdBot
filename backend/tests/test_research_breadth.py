"""Coverage checks across research modes, without a live model or browser."""

import pytest

from app.agent.answer_scope import observed_coverage, research_gaps
from app.research.coverage import coverage_gaps
from test_factual_obligations import fixture
from test_research_objective import answer, engine


@pytest.mark.parametrize("request_text,statement,covered", [
    ("Describe the Delta archive.", "The Delta archive contains handwritten logs.", True),
    ("Summarise the Delta archive.", "The Delta gallery displays handwritten logs.", False),
    ("Outline the functions of the Triad converter.", "The Triad converter translates digital signals.", True),
    ("Describe the Triad converter's functions.", "The Triad converter is blue.", False),
    ("What are the key features of the Elm camera?", "The Elm camera records sound.", True),
    ("Give an overview of the Elm camera.", "The Elm camera.", False),
    ("Tell me about Amber Relay.", "Amber Relay is an offline audio recorder.", True),
    ("Tell me about Amber Relay and Sage Beacon.", "Amber Relay records audio.", False),
    ("Summarize the history of steelmaking.", "Steelmaking uses steel furnaces.", False),
    ("Explain the causes of rainfall.", "The storm caused damage to many villages.", False),
    ("Why did Meridian College close?", "Meridian College closed on Monday.", False),
    ("Explain why Meridian College closed.", "Meridian College closed due to flooding.", True),
    ("Did the mayor approve the permit?", "The mayor approved the permit.", True),
    ("Does the treasurer supervise the auditor?", "The auditor supervises the treasurer.", False),
    ("Is the northern lab licensed?", "The northern lab is not licensed.", True),
    ("Is the northern lab licensed?", "The southern lab is licensed.", False),
    ("Does the Salina library lend films?", "The Salina library might lend films.", False),
    ("Check whether the Salina library lends films.", "The Salina library lends films.", True),
    ("Verify that the Mora campus is open.", "The Mora campus is open.", True),
    ("Is the hill trail open?", "Is the hill trail open?", False),
    ("Is it open?", "The east station is open.", False),
    ("Why?", "The measurement is outside the expected range.", False),
    ("Please report the current depreciation rate.", "Equipment depreciation is tracked.", False),
    ("Could you please describe the archive?", "The archive houses rare manuscripts.", True),
    ("Can you summarize the county finances?", "The county purchased bicycles.", False),
    ("Why was the factory closed?", "The factory was closed due to contamination.", True),
    ("Explain how the cutter works.", "The cutter uses a vibrating blade.", True),
    ("Does the scale record changes?", "The scale will record changes next month.", False),
    ("Does the scale record changes?", "The scale does not currently record changes.", True),
    ("Does the scale record changes?", "The scale stores a record of changes.", False),
    ("Did the cabinet ratify the order?", "The cabinet ratified the order.", True),
    ("Is the licence available?", "The licence is not available.", True),
    ("Does the ticket cost $6?", "The ticket costs £6.", False),
    ("Does the ticket cost $6?", "The ticket costs $6 per hour.", False),
    ("Does the ticket cost $6 per hour?", "The ticket costs $6 per hour.", True),
    ("Where was the oven built?", "The oven was built in New York.", True),
    ("Where was the oven built?", "The oven was built in the northern suburbs.", True),
    ("Where was the oven built?", "The oven was built in April.", False),
])
def test_an_optimistic_verifier_cannot_waive_the_requested_subject_or_relation(request_text, statement, covered):
    claims, evidence = fixture(statement)
    gaps = coverage_gaps(request_text, [], claims, evidence)
    assert (not gaps) is covered
    spec = {"objective": request_text, "success_criteria": [request_text]}
    checks = [{"criterion": request_text, "met": True, "evidence_ids": ["0"]}]
    assert research_gaps(spec, checks, list(evidence.values()), claims) == gaps


def test_denied_answer_cannot_borrow_an_affirmative_citation():
    question = "Does the board review appeals?"
    claims, evidence = fixture("The board does not review appeals.", "The board reviews appeals.")
    assert not coverage_gaps(question, [], claims[:1], evidence)
    assert coverage_gaps(question, [], [dict(claims[0], evidence_ids=["1"])], evidence)


def test_a_later_binary_condition_stays_attached_to_the_objective_and_the_cited_answer():
    question = "Describe the Reef Institute and does the Reef Institute teach optics?"
    claims, evidence = fixture("The Reef Institute trains engineers.", "The Reef Institute teaches optics.")
    assert coverage_gaps(question, [], claims[:1], evidence)
    assert not coverage_gaps(question, [], claims, evidence)


def test_regained_progress_needs_the_supported_predicate_after_an_interruption():
    question = "Can the east depot receive parcels?"
    spec = {"objective": question, "success_criteria": [question]}
    _, evidence = fixture("The east depot can receive parcels.", "The east depot ships parcels.")
    for row in evidence.values():
        row["criteria_hints"] = [question]
    progress = observed_coverage(spec, list(evidence.values()), [], [question])
    assert progress["criteria"][question] == ["0"]


@pytest.mark.parametrize("complete", [True, False])
async def test_multi_subject_quick_answer_requires_each_topic_on_recovery(complete):
    question = "Describe Copal Studio and Pine Hall."
    passages = ("Copal Studio hosts exhibitions.", "Pine Hall offers lectures.", "Copal Studio has a cafe.")
    result, saved = await answer(question, [0, 1 if complete else 2], passages=passages)
    restored = await engine(question, saved=saved).run()
    assert restored["verification"] == result["verification"]
    assert result["verification"]["complete"] is complete


def test_comparison_needs_its_subjects_in_the_claim_and_in_that_claims_references():
    question = "Compare Drift Tower and Rain Tower on height."
    _, rows = fixture("The height of Drift Tower is 61 metres.", "The height of Rain Tower is 45 metres.",
                      "The height of Snow Tower is 20 metres.")
    claim = {"text": "Drift has a greater height than Rain.", "evidence_ids": ["0", "1"]}
    assert not coverage_gaps(question, [], [claim], rows)
    assert coverage_gaps(question, [], [dict(claim, evidence_ids=["0", "2"])], rows)
    assert coverage_gaps(question, [], [dict(claim, text="Drift Tower has a height of 61 metres.")], rows)
    assert coverage_gaps(question[:-1] + " and width.", [], [claim], rows)


def test_a_comparison_can_use_abbreviations_and_rendered_fields_under_the_right_heading():
    question = "Compare Bay Station and Canal Station on evening departures."
    _, rows = fixture("Bay Station has evening departures every 15 minutes.", "Evening departures: 30 min")
    rows["1"].update(extraction_method="rendered_dom", heading="Canal Station", row=True)
    claim = {"text": "Bay has more frequent evening departures than Canal.", "evidence_ids": ["0", "1"]}
    assert not coverage_gaps(question, [], [claim], rows)
    rows["1"]["heading"] = "Harbor Station"
    assert coverage_gaps(question, [], [claim], rows)


def test_comparing_prices_keeps_subjects_bound_when_headings_expand_short_labels():
    question = "Compare prices for the modern press versus the portable scanner."
    _, rows = fixture("The modern press costs 980 dollars.", "The scanner costs 280 dollars.")
    rows["1"].update(extraction_method="rendered_dom", heading="Portable scanner")
    claim = {"text": "The press costs $700 more than the portable scanner.", "evidence_ids": ["0", "1"]}
    assert not coverage_gaps(question, [], [claim], rows)
    rows["1"]["quote"] = "The desktop scanner costs 280 dollars."
    assert coverage_gaps(question, [], [claim], rows)
