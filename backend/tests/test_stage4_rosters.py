"""Quantified property questions require an observed, closed list of named subjects."""
import pytest

from app.agent.answer_scope import question_gaps, research_gaps, requirement_supported
from app.research.coverage import coverage_gaps


QUESTION = "What is the height of every listed monument?"
LIST = "Listed monuments: Rose Arch, Beacon Tower."
ANSWER = "Rose Arch is 42 m tall."
OTHER = "Beacon Tower is 170 m tall."


def rows(*texts):
    sources = {str(i): {"id": str(i), "quote": text} for i, text in enumerate(texts)}
    return [{"text": row["quote"], "evidence_ids": [key]} for key, row in sources.items()], sources


@pytest.mark.parametrize(("texts", "success"), [
    ((LIST, ANSWER, OTHER), True),
    (("Listed monuments: Beacon Tower and Rose Arch.", OTHER, ANSWER), True),
    ((ANSWER, OTHER), False),
    ((LIST, ANSWER), False),
    ((LIST, ANSWER, ANSWER), False),
    ((LIST, ANSWER, "Beacon Tower Annex is 170 m tall."), False),
    ((LIST, ANSWER, "Beacon Tower is 170 m long."), False),
    ((LIST, ANSWER, "Beacon Tower may be 170 m tall."), False),
    ((LIST, ANSWER, OTHER, "Listed monuments: Beacon Tower, Rose Arch, Elm."), False),
    (("Listed bridges: Rose Arch, Beacon Tower.", ANSWER, OTHER), False),
    (("Listed historical monuments: Rose Arch, Beacon Tower.", ANSWER, OTHER), False),
    (("Listed monuments: Rose Arch, Beacon Tower and others.", ANSWER, OTHER), False),
    (("Listed monuments: Rose Arch, Beacon Tower, etc.", ANSWER, OTHER), False),
    (("Listed monuments: Rose Arch, Rose Arch.", ANSWER), False),
    (("Listed monuments: Rose Arch or Beacon Tower.", ANSWER, OTHER), False),
    (("Listed monuments: Rose Arch, Beacon Tower...", ANSWER, OTHER), False),
])
def test_named_roster_requires_every_property(texts, success):
    claims, sources = rows(*texts)
    assert (not coverage_gaps(QUESTION, (), claims, sources)) is success


@pytest.mark.parametrize("review", [question_gaps, research_gaps])
def test_omission_from_criteria_or_claims_blocks_publication(review):
    claims, sources = rows(LIST, ANSWER, OTHER)
    specification = {"objective": QUESTION, "success_criteria": [QUESTION]}
    approved = [{"criterion": QUESTION, "met": True, "evidence_ids": list(sources)}]
    assert requirement_supported(specification, QUESTION, list(sources), sources.values())
    assert not review(specification, approved, sources.values(), claims)
    for missing in sources:
        included = [key for key in sources if key != missing]
        assert review(specification, approved, sources.values(), [claims[int(key)] for key in included])
        partial = [{**approved[0], "evidence_ids": included}]
        assert review(specification, partial, sources.values(), claims)


def test_large_list_exceeds_existing_requirement_budget():
    names = [f"Memorial {i}" for i in range(33)]
    claims, sources = rows("Listed monuments: " + ", ".join(names), *(name + " is 20 m tall." for name in names))
    assert "coverage_limit" in coverage_gaps(QUESTION, [], claims, sources)


@pytest.mark.parametrize("review", [question_gaps, research_gaps])
def test_selectively_citing_shorter_roster_does_not_establish_completeness(review):
    claims, sources = rows(LIST, ANSWER, OTHER, "Listed monuments: Rose Arch, Beacon Tower, Field Bridge.")
    approved = [{"criterion": QUESTION, "met": True, "evidence_ids": ["0", "1", "2"]}]
    assert review({"objective": QUESTION}, approved, sources.values(), claims[:3])


def test_metadata_may_not_define_the_observed_roster():
    claims, sources = rows(LIST, ANSWER, OTHER)
    sources["0"]["extraction_method"] = "metadata"
    assert coverage_gaps(QUESTION, [], claims, sources)
