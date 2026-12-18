"""Grounded coverage checks without an agent, model, browser or synthetic step identifiers."""
import pytest

from app.research.coverage import coverage_gaps, fact_audit


def fixture(*texts):
    rows = {str(n): dict(id=str(n), quote=text, url="https://site." + name + "/source")
            for n, (text, name) in enumerate(zip(texts, ["red.org", "blue.net", "green.edu", "orange.gov"]))}
    return [dict(text=row["quote"], evidence_ids=[key]) for key, row in rows.items()], rows


def test_one_criterion_cannot_pool_subject_attribute_and_answer_across_statements():
    question = "What is the wavelength of the Iris emitter?"
    claims, rows = fixture("The Iris emitter has an external switch.",
                           "The Topaz emitter has a wavelength of 590 nm.",
                           "The Iris emitter has a wavelength of 470 nm.")
    assert coverage_gaps(question, [question], claims[:2], rows) == ["question_focus"]
    assert not coverage_gaps(question, [], claims[2:], rows)
    assert coverage_gaps(question, [], [dict(claims[2], evidence_ids=["0", "1"])], rows)


def test_each_event_needs_its_own_support_even_when_the_question_is_split():
    question = "Who designed the Altair bridge and when was it completed?"
    checks = ["Who designed the Altair bridge?", "When was it completed?"]
    claims, rows = fixture("J. Lowe designed the Altair bridge.", "The Altair bridge was completed in 1925.")
    assert not coverage_gaps(question, checks, claims, rows)
    assert coverage_gaps(question, [], claims[:1], rows) == ["event_time"]
    assert coverage_gaps(question, checks, claims[1:], rows) == ["question_focus"]


def test_no_subject_transfers_from_misleading_titles_or_headings_to_prose():
    question = "What is the volume of the Jade vessel?"
    claims, rows = fixture("The Grey vessel has a volume of 112 litres.")
    rows["0"].update(source_title="Jade vessel", heading="Jade vessel", extraction_method="rendered_dom")
    assert coverage_gaps(question, [], claims, rows)
    claims, rows = fixture("Volume: 85 litres")
    rows["0"].update(heading="Jade vessel", extraction_method="rendered_dom")
    assert not coverage_gaps(question, [], claims, rows)


def test_different_domains_and_linking_more_sources_do_not_prove_corroboration():
    question = "What is the diameter of the Halo ring? Use two independent sources."
    claims, rows = fixture("The Halo ring has a diameter of 2 metres.",
                           "The Halo ring diameter measures 2 metres.",
                           "The Halo ring is made of recycled zinc.")
    assert not coverage_gaps(question, [], claims[:2], rows)
    assert coverage_gaps(question, [], claims[:2], rows, lineages={"0": "shared", "1": "shared"})
    assert coverage_gaps(question, [], claims[::2], rows)
    assert coverage_gaps(question, [], claims[:1], rows)
    copied = dict(rows["1"], quote=rows["0"]["quote"])
    assert coverage_gaps(question, [], [claims[0], dict(claims[1], text=copied["quote"])], {**rows, "1": copied})
    changed = dict(rows["1"], quote="The Halo ring diameter measures 23 metres.")
    assert coverage_gaps(question, [], [claims[0], dict(claims[1], text=changed["quote"])], {**rows, "1": changed})


@pytest.mark.parametrize(("bound", "gap"), [
    ("at least two", None), ("exactly two", "maximum_fact_count"),
    ("up to 2", "maximum_fact_count"), ("four", "fact_count"),
])
def test_count_limits_are_per_topic_not_per_claim_or_citation(bound, gap):
    question = f"Give {bound} facts about Merle Academy and one detail about Tern Academy."
    claims, rows = fixture("Merle Academy sponsors arts residencies.", "Merle Academy teaches Latin.",
                           "Merle Academy runs summer camps.", "Tern Academy operates a greenhouse.")
    audits = fact_audit(question, [], claims, rows)
    assert [(r["verified"], r["gap"]) for r in audits] == [(3, gap), (1, None)]
    collected = []
    assert coverage_gaps(question, [], claims, rows, audit=collected) == ([gap] if gap else [])
    assert collected == audits
    assert "fact_count" in coverage_gaps(question, [], claims[:3], rows)


def test_repeated_assertions_and_unselected_citations_cannot_make_up_a_count():
    question = "Give two facts about the Monsoon survey in 2021."
    claims, rows = fixture("The Monsoon survey mapped 81 districts in 2021.",
                           "The Monsoon survey studied 800 villages in 2012.")
    assert coverage_gaps(question, [], [*claims, claims[0]], rows) == ["fact_count"]
    assert fact_audit(question, [], claims, rows)[0]["verified"] == 1


def test_one_relation_cannot_be_counted_twice_and_assignment_need_not_be_greedy():
    question = "Give one fact about the Sintra mine and one fact about the Mica cave."
    claims, rows = fixture("The Sintra mine and the Mica cave share an access route.",
                           "The Sintra mine closed in 1964.")
    assert coverage_gaps(question, [], claims[:1], rows) == ["fact_allocation"]
    assert not coverage_gaps(question, [], claims, rows)


def test_reordered_terms_in_duplicate_citations_do_not_add_facts():
    question = "Give two facts about the Yukon library."
    claims, rows = fixture("The Yukon library has a workshop.", "A workshop is at the Yukon library.")
    assert coverage_gaps(question, [], claims, rows) == ["fact_count"]


@pytest.mark.parametrize(("question", "answer", "covered"), [
    ("What is the price of the Lattice trellis?", "The Lattice trellis has a $7 installation fee.", False),
    ("What is the price of the Lattice trellis?", "The Lattice trellis is $59.", True),
    ("How much does the Lattice trellis cost?", "The price of the Lattice trellis is $61.", True),
    ("When does Hawthorne Gallery close?", "Hawthorne Gallery does not close on Sundays.", False),
    ("When does Hawthorne Gallery close?", "Hawthorne Gallery closes daily at 6 pm.", True),
    ("Who designed the Mellor monument?", "Y. Flynn did not design the Mellor monument.", False),
    ("Who designed the Mellor monument?", "D. Holt designed the Mellor monument.", True),
])
def test_the_answer_must_bind_the_dimension_and_assert_the_requested_event(question, answer, covered):
    claims, rows = fixture(answer)
    assert (not coverage_gaps(question, [], claims, rows)) is covered
