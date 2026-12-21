"""Direct candidate tests. The runner owns the final permission and action gates."""
from dataclasses import replace

import pytest

from app.agent.contracts import Decision
from app.agent.discovery import search_attempt_key
from app.agent.read_proposals import ReadProposals, enumeration_destination
from app.security import Policy

INDEX = "https://station.test/"
FIELD = dict(element_id="q", name="Search", role="searchbox", tag="input", type="search", actionable=True)
PAGE = {"url": INDEX, "elements": [FIELD]}


@pytest.fixture
def reads():
    return ReadProposals(objective="Northern Plains Spring Survey Guide", policy=Policy(["station.test"]),
                         read_search=True, auto_search=True, title_lookup=True, approved_posts=(),
                         attempts=(), openers=(), alternative=lambda page: None)


def test_shorter_title_only_for_discovery_and_no_charges_during_selection(reads):
    attempts = [search_attempt_key(FIELD, reads.objective, INDEX)]
    reads = replace(reads, attempts=attempts)
    result, opener = reads.after_research(PAGE, final=False, complex_plan=False, has_evidence=False)
    assert result.text == "Northern Plains Spring Survey" and opener is None
    assert reads.after_structure(PAGE, groups=(), research_has_evidence=False,
                                 track_scroll=False, recent_actions=()) is None
    assert attempts == [search_attempt_key(FIELD, reads.objective, INDEX)]


def test_recovery_uses_the_current_page_and_never_displaces_a_group(reads):
    consulted = []
    reads = replace(reads, alternative=consulted.append)
    assert reads.general(PAGE, {}, set)[0].target.element_id == "q"
    fresh = {"url": INDEX, "elements": []}
    scrolls = [{"action": "SCROLL", "outcome": {"after_url": INDEX}}] * 2
    for groups in ([{"id": "g1"}], []):
        assert reads.after_structure(fresh, groups=groups, research_has_evidence=False,
                                     track_scroll=True, recent_actions=scrolls) is None
        assert consulted == ([] if groups else [fresh])


@pytest.mark.parametrize("allowed,automatic", [(False, False), (False, True), (True, False)])
def test_no_automatic_query_when_either_gate_is_closed(reads, allowed, automatic):
    reads = replace(reads, read_search=allowed, auto_search=automatic)
    assert reads.blocked(PAGE) == (None, None)
    assert reads.after_research(PAGE, final=False, complex_plan=False, has_evidence=False) == (None, None)
    assert reads.after_structure(PAGE, groups=(), research_has_evidence=False,
                                 track_scroll=True, recent_actions=()) is None


@pytest.mark.parametrize("change", [{"role": "button"}, {"element_id": "stale"}, {"form": {"method": "GET"}}])
def test_only_an_observed_ordinary_link_can_be_replaced(change):
    click = Decision(decision="CLICK", target={"element_id": "ref"}, observation="Link", reason="Read",
                     confidence=1, expected_result="Station record")
    link = {"role": "link", "element_id": "ref", "href": INDEX + "station"}
    assert enumeration_destination(click, {"elements": [link]}) == link["href"]
    assert enumeration_destination(click, {"elements": [{**link, **change}]}) is None


def test_post_capture_preserves_destination_unless_it_repeats_without_progress(reads):
    decision = Decision(decision="NAVIGATE", url=INDEX + "station", observation="Link", reason="Read",
                        confidence=1, expected_result="Station record")
    assert reads.after_preflight(PAGE, decision, repeated=False, captured=True) is decision
    assert reads.after_preflight(PAGE, decision, repeated=True, captured=True).decision == "SEARCH"
    with pytest.raises(ValueError, match="No unexplored"):
        replace(reads, read_search=False).after_preflight(PAGE, decision, repeated=True, captured=True)
