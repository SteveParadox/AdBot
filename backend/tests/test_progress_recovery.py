"""Pressure, eligibility and restored progress in the read-only selector."""
import json

import pytest

from app.agent.adaptation import progress, read_issue, recommend, record_read, retired_sources
from app.agent.contracts import Decision
from app.agent.planning import initial_plan, specification
from app.agent.progress import guard_strategy
from app.agent.runner import AgentRunner
from app.security import Policy


URL = "https://equipment.test/"


def task():
    contract = specification("What is the depth of Cedar Run?", ["depth", "area"], {}, ["equipment.test"])
    return {"planning": initial_plan(contract, 20, False), "evidence": []}


def tick(memory, step):
    return progress(memory, step=step, remaining=20-step, research=True, controls=0)


@pytest.mark.parametrize("change", ["criterion", "dependency"])
def test_an_unseen_branch_can_advance_while_the_total_is_flat_without_forgiving_oscillation(change):
    memory = task()
    memory["evidence"] = [{"id": "a", "quote": "A source passage."}]
    for step in range(1, 15):
        # Losing support in one branch does not erase gains in a sibling.
        index = int(step > 10 and step % 2)
        if change == "criterion":
            memory["research_coverage"] = {"criteria": {["depth", "area"][index]: ["a"]}}
        else:
            for pos, node in enumerate(memory["planning"]["plan"]["subtasks"]):
                node["status"] = "completed" if pos == index else "pending"
        response = tick(memory, step)
        memory = json.loads(json.dumps(memory))
        if step == 11:
            assert response["stagnation"] == 0
            assert memory["planning"]["observed_progress"]["advanced"]
    assert response["stagnation"] == 3


@pytest.mark.parametrize("new", ["title change", "same", "reordered", "changed"])
def test_changing_only_the_record_id_or_presentation_cannot_reset_the_read_guard(new):
    action = Decision(decision="NAVIGATE", url=URL + "target", observation="One link",
                      reason="Inspect source", confidence=1, expected_result="Facts")
    page = {"url": URL, "title": "Cedar Run", "research_chunks": [{"quote": "Source passage."}]}
    row = {"quote": "Depth: 5 metres.", "source_title": "Cedar Run", "id": "first"}
    memory = {"evidence": [row]}
    for _ in range(2):
        guard_strategy(memory, action, page)
    extra = {**row, "id": "other", "quote": " Depth:  5 metres. "}
    if new == "title change":
        extra.update(source_title="Creek")
    if new == "changed":
        extra.update(quote="Depth: 12 metres.")
    memory["evidence"].append(extra)
    if new == "reordered":
        memory["evidence"].reverse()
        page["research_chunks"][0]["quote"] = "   Source    passage."
    if new in {"changed", "title change"}:
        guard_strategy(memory, action, page)
    else:
        with pytest.raises(ValueError, match="Semantic navigation loop"):
            guard_strategy(memory, action, page)


@pytest.mark.parametrize("status", [200, 201, 203, 401, 403, 407, 429, 451, 503, None])
def test_ineligible_or_usable_response_is_not_a_source_switch(status):
    memory = task()
    record_read(memory, 1, URL, {"http_status": status})
    assert not read_issue(memory, {}, 2, 2)


def test_pressure_alone_cannot_spend_a_refresh_on_a_live_page_or_erase_an_earlier_observation():
    memory = task()
    page = {"http_status": 200, "relevance": {"category": "irrelevant_page"}}
    record_read(memory, 1, URL, page)
    assert not read_issue(memory, page, 2, 2)
    memory["adaptive_budget"] = {"max_model_calls": 3, "tier": "simple"}
    memory["model_requests"] = [{}]
    assert read_issue(memory, page, 2, 2) == "empty_document"
    assert not read_issue(memory, page, 2, 3)
    for elt in [{"role": "status"}, {"role": "progressbar"}, {"busy": True}]:
        assert not read_issue(memory, {**page, "elements": [elt]}, 2, 2)
    memory["evidence"].append({"id": "1", "quote": "Observed passage."})
    assert not read_issue(memory, page, 2, 2)
    assert memory["evidence"][0]["id"] == "1"


def test_read_issue_cannot_override_review_or_admit_navigation_after_the_last_useful_step():
    signal = dict(failure="navigation_failed", alternatives=["alternative_source"], requests_left=2)
    assert recommend({**signal, "steps_left": 1})["strategy"] == "stop"
    assert recommend({**signal, "steps_left": 2, "contradictions": 1})["strategy"] == "verify"
    assert recommend({**signal, "steps_left": 2})["strategy"] == "alternative_source"
    assert recommend({**signal, "steps_left": 2, "alternatives": []})["strategy"] == "stop"


def test_read_record_is_bounded_redacted_reusable_only_when_fresh_and_cannot_grant_permission():
    memory = task()
    for step in range(1, 24):
        record_read(memory, step, URL + f"{step}?order=b&sort=asc")
    memory = json.loads(json.dumps(memory))
    issues = memory["planning"]["read_issues"]
    assert len(issues) == 20 and URL not in json.dumps(issues)
    assert read_issue(memory, {}, 24, 2) == "navigation_failed"
    for page in [{"blocking_modal": True}, {"dialogs": [{"visible": True}]}]:
        assert not read_issue(memory, page, 24, 2)
    assert not read_issue(memory, {}, 24, 1)
    assert not read_issue(memory, {}, 25, 2)
    link = URL + "23?sort=asc&order=b"
    assert retired_sources(memory, {"elements": [{"href": link}]}) == {link}
    runner = AgentRunner.__new__(AgentRunner)
    runner.policy = Policy(["equipment.test"], {"excluded_patterns": ["*/unavailable"]})
    runner.factual_lookup = True
    runner.memory = memory
    page = {"url": URL + "start"}
    for target in [link, URL + "unavailable", "https://outside.invalid/path", URL + "start"]:
        memory["discovery_frontier"] = {target: {"score": 30, "url": target}}
        assert runner.discovery_alternative(page) is None
    memory["visited_urls"] = [page["url"]]
    memory["discovery_frontier"] = {URL + "allowed": {"score": 30, "url": URL + "allowed",
                                                    "observed_on": URL + "unvisited"}}
    assert runner.discovery_alternative(page) is None
    memory["discovery_frontier"][URL + "allowed"]["observed_on"] = page["url"]
    assert runner.discovery_alternative(page).url == URL + "allowed"
    runner.factual_destination = "Explicit source"
    assert runner.discovery_alternative(page) is None


def test_response_error_content_cannot_supply_fresh_links_to_recover_a_missing_source():
    runner = AgentRunner.__new__(AgentRunner)
    runner.memory, runner.factual_lookup = task(), True
    runner.objective = runner.memory["planning"]["specification"]["objective"]
    runner.policy = Policy(["equipment.test"])
    link = {"name": "Cedar Run Depth", "role": "link", "href": URL + "detail", "actionable": True}
    page = {"url": URL, "elements": [link], "http_status": 404}
    runner.remember_discovery(page)
    assert runner.discovery_alternative(page) is None
    runner.remember_discovery({**page, "http_status": 200})
    assert runner.discovery_alternative(page).url == link["href"]


@pytest.mark.parametrize("condition", ["only", "according", "denial", "dependent"])
def test_no_automatic_transfer_for_source_limited_questions(condition):
    memory = task()
    spec = memory["planning"]["specification"]
    if condition == "only":
        spec["constraints"] = ["only use the survey page"]
    if condition == "according":
        spec["objective"] = "According to the survey, what is the depth of Cedar Run?"
    if condition == "denial":
        spec["constraints"] = ["never open an additional source"]
    if condition == "dependent":
        spec["success_criteria"] = ["Answer according to the written survey"]
    record_read(memory, 1, URL + "start", {"http_status": 404})
    assert not read_issue(memory, {}, 2, 2)
