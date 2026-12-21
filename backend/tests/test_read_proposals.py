"""Keep read proposals observable through the original runner's review boundary.

Exercise a leased task, persisted observation, permissions, strategy, planning
guard and checkpoints. No browser action, network request or model call.
"""
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent.contracts import Decision
from app.agent.discovery import MAX_SEARCH_ATTEMPTS
from app.agent.routing import select_route
from app.agent.runner import AgentRunner
from app.config import settings
from app.db import AgentStep, AgentTask, transaction
from app.jobs import claim
from test_agent import agent_config, new_task  # noqa: F401

pytestmark = pytest.mark.usefixtures("agent_config")
ROOT = "http://127.0.0.1:8765/"
GENERAL = "List all weather stations"
ENUMERATION = "List weather stations"
QUESTION = "What is the area of Alpine Region?"
SEARCH = dict(element_id="q", tag="input", type="search", role="searchbox", name="Search", actionable=True)
OPENER = dict(element_id="open", role="button", name="Search", actionable=True, visible=True)
CATALOG = dict(element_id="link", role="link", actionable=True, ordinary_link=True, visible=True,
               href=ROOT + "weather", name="Weather stations catalog")
GROUP = dict(id="g1", kind="table", label="Inventory", observed_count=4)
FAILED = dict(decision="FAIL", reason=" No  progress ", text="Stop")


class AtReview(Exception):
    pass


async def choose(client, target, objective, *elements, groups=(), model=None, seed=None, steps=4, preflight_errors=(), **options):
    job = new_task(client, target, objective, mode="autonomous", memory_enabled=False, max_steps=steps, **options)
    runner = AgentRunner(*claim())
    assert runner.id == job["id"]
    route = select_route(objective, runner.options)
    runner.research_mode = route.name in {"research", "comparison", "informational"}
    runner.memory.update(seed or {})
    events = []

    async def navigate(url):
        assert url == ROOT

    async def observe(**kwargs):
        events.append("observe")
        return dict(url=ROOT, title="Index", text="", headings=[], elements=list(elements), record_groups=groups,
                    http_status=200, fingerprint="index", screenshot_path=None)

    failures = iter(preflight_errors)

    async def permitted(url):
        events.append(url)
        if failure := next(failures, None):
            raise failure
        return runner.policy.check(url)

    async def decide(kind, payload, schema, observation):
        assert kind == "decide" and schema is Decision and model is not None
        events.append("model")
        return Decision(observation="Index visible", expected_result="Review", confidence=1,
                        **{"reason": "Try a source", **model})

    async def review(step_id, decision, controller, page):
        with transaction() as session:
            step = session.get(AgentStep, step_id)
            assert step.job_id == runner.id and step.decision == decision.model_dump()
            assert step.observation["fingerprint"] == page["fingerprint"]
            saved = session.get(AgentTask, runner.id).memory
        raise AtReview(decision, saved)

    controller = SimpleNamespace(navigate=navigate, observe=observe, engine=SimpleNamespace(phase=nullcontext),
                                 observer=SimpleNamespace(structural_groups={}, safe_text=str, sanitize=lambda data: data),
                                 tabs={}, active="t1")
    runner.permitted, runner.ask_model, runner.review = permitted, decide, review
    with pytest.raises(AtReview) as stop:
        await runner.execute_routed_steps(controller, route, runner.research_mode)
    decision, saved = stop.value.args
    assert events.pop(0) == "observe"
    return decision, events, saved


@pytest.mark.parametrize("allowed,attempts", [(True, 0), (False, 0), (True, MAX_SEARCH_ATTEMPTS)])
async def test_general_search_precedes_strong_frontier_only_while_permitted(client, target, allowed, attempts):
    decision, events, saved = await choose(client, target, GENERAL, CATALOG, OPENER, SEARCH,
                                          allow_search_input=allowed, seed={"search_attempts": ["past"] * attempts})
    if allowed and attempts == 0:
        assert decision.decision == "SEARCH" and decision.target.element_id == "q"
        assert decision.text == "weather stations" and events == []
        assert len(saved["search_attempts"]) == 1 and not saved.get("search_openers")
    else:
        assert decision.decision == "NAVIGATE" and events == [CATALOG["href"]]
        assert saved["search_attempts"] == ["past"] * attempts


@pytest.mark.parametrize("objective", [GENERAL, QUESTION])
async def test_opener_consumed_once_before_review(client, target, objective):
    decision, events, saved = await choose(client, target, objective, OPENER)
    assert decision.decision == "CLICK" and decision.target.element_id == "open" and events == []
    assert saved["search_openers"] == [[ROOT, "button", "search", None]]


@pytest.mark.parametrize("objective", ["Alpine Region", "Visit Alpine Region. What is the area?"])
async def test_title_or_requested_link_beats_site_search(client, target, objective):
    link = dict(CATALOG, name="Alpine Region", href=ROOT + "alpine-region")
    decision, events, saved = await choose(client, target, objective, SEARCH, link)
    assert decision.decision == "NAVIGATE" and decision.url == link["href"]
    assert events == [link["href"]] and "search_attempts" not in saved


async def test_sparse_page_uses_one_observation_before_model(client, target):
    decision, events, _ = await choose(client, target, QUESTION)
    assert decision.decision == "OBSERVE" and events == []


@pytest.mark.parametrize("scope", ["last_step", "first_block", "already_reassessed", "link"])
async def test_fail_recovery_is_bounded_and_checkpointed(client, target, scope):
    link = dict(CATALOG, name="Weather", href=ROOT + "forecast")
    elements = [link] if scope == "link" else []
    decision, events, saved = await choose(client, target, GENERAL, *elements, model=FAILED,
                                          seed={"terminal_reassessment": scope == "already_reassessed"},
                                          steps=1 if scope == "last_step" else 4)
    if scope in {"last_step", "already_reassessed"}:
        assert decision.decision == "FAIL" and decision.text == "No progress"
        assert events == ["model"] and "terminal_failure_feedback" not in saved
    else:
        assert saved["terminal_failure_feedback"] == "No progress"
        if scope == "link":
            assert decision.decision == "NAVIGATE" and events == ["model", link["href"]]
        else:
            assert decision.decision == "OBSERVE" and events == ["model"] and saved["terminal_reassessment"]


@pytest.mark.parametrize("kind", ["CLICK", "NAVIGATE"])
@pytest.mark.parametrize("already_visited", [False, True])
async def test_enumeration_checks_destination_before_preferring_search(
        client, target, kind, already_visited):
    link = dict(CATALOG, href=ROOT if already_visited else CATALOG["href"])
    model = {"decision": kind, **({"url": link["href"]} if kind == "NAVIGATE" else {"target": {"element_id": "link"}})}
    decision, events, saved = await choose(client, target, ENUMERATION, link, SEARCH, groups=[GROUP], model=model)
    assert decision.decision == "SEARCH" and events == ["model", link["href"]]
    assert len(saved["search_attempts"]) == 1


@pytest.mark.parametrize("changes", [{"input_method": "keyboard"}, {"expected_text": "Directory"}])
async def test_enumeration_preserves_explicit_click_details(client, target, changes):
    model = dict(decision="CLICK", target={"element_id": "link"}, **changes)
    decision, events, _ = await choose(client, target, ENUMERATION, CATALOG, SEARCH, groups=[GROUP], model=model)
    assert events == ["model", CATALOG["href"]]
    assert decision.decision == "CLICK"


@pytest.mark.parametrize("scrolls", [1, 2])
async def test_stalled_enumeration_switches_to_observed_frontier(client, target, scrolls):
    recent = [{"action": "SCROLL", "outcome": {"after_url": ROOT, "information_progress": False}}] * scrolls
    decision, events, _ = await choose(client, target, ENUMERATION, CATALOG, seed={"recent_actions": recent},
                                       model={"decision": "OBSERVE"})
    if scrolls == 2:
        assert decision.decision == "NAVIGATE" and events == [CATALOG["href"]]
    else:
        assert decision.decision == "OBSERVE" and events == ["model"]


@pytest.mark.parametrize("approved", [False, True])
async def test_post_requires_task_permission_even_with_site_search_enabled(client, target, approved):
    endpoint = ROOT + "lookup"
    post = dict(SEARCH, form={"method": "POST", "action": endpoint})
    approvals = [{"url": endpoint, "query_field": "q", "verified_read_only": True}] if approved else []
    decision, events, _ = await choose(client, target, GENERAL, post, CATALOG, approved_post_search=approvals)
    assert decision.decision == ("SEARCH" if approved else "NAVIGATE")
    assert events == ([] if approved else [CATALOG["href"]])


async def test_rejected_enumeration_destination_cannot_be_silently_replaced(client, target, monkeypatch):
    monkeypatch.setattr(settings(), "agent_max_retries", 1)
    model = {"decision": "NAVIGATE", "url": "https://outside.invalid/records"}
    with pytest.raises(RuntimeError, match="bounded discovery"):
        await choose(client, target, ENUMERATION, CATALOG, SEARCH, groups=[GROUP], model=model)
    with transaction() as session:
        step = session.scalar(select(AgentStep))
        assert step.status == "failed" and step.decision["url"] == model["url"]
        assert not session.get(AgentTask, step.job_id).memory.get("search_attempts")


async def test_no_repeat_of_a_checkpointed_opener(client, target):
    seed = {"search_openers": [[ROOT, "button", "search", None]]}
    decision, events, saved = await choose(client, target, GENERAL, OPENER, CATALOG, seed=seed)
    assert decision.decision == "NAVIGATE" and events == [CATALOG["href"]]
    assert saved["search_openers"] == seed["search_openers"]


async def test_unanswered_final_lookup_declines_to_spend_the_last_step_searching(client, target):
    prior = dict(id="row1", quote="Alpine Region: Guide", url=ROOT)
    seed = {"evidence": [prior], "informational_evidence": ["row1"]}
    decision, events, saved = await choose(client, target, QUESTION, SEARCH, seed=seed, steps=1)
    assert decision.decision == "FAIL" and "Insufficient evidence" in decision.text
    assert not events and saved["evidence"] == [prior] and not saved.get("search_attempts")


@pytest.mark.parametrize("opener", [False, True])
async def test_transient_preflight_is_not_a_failed_action(client, target, opener):
    from app.security import PolicyError

    link = dict(CATALOG, name="Site search") if opener else CATALOG
    selected, events, saved = await choose(
        client, target, GENERAL, link,
        preflight_errors=[PolicyError("robots.txt unavailable")],
    )
    assert selected.decision == ("CLICK" if opener else "NAVIGATE")
    assert events.count(link["href"]) == 2
    assert len(saved.get("search_openers", [])) == int(opener)
    assert saved.get("policy_restrictions", {}) == {}


async def test_search_link_excluded_from_the_saved_frontier(client, target):
    link = dict(CATALOG, name="Site search")
    eligible = dict(CATALOG, element_id="inventory", href=ROOT + "second")
    seed = {"discovery_frontier": {link["href"]: {"url": link["href"], "score": 100}}}
    decision, events, saved = await choose(client, target, GENERAL, link, eligible, seed=seed,
                                            success_criteria=["Do not open site search."])
    assert decision.decision == "NAVIGATE" and decision.url == eligible["href"]
    assert link["href"] not in events and link["href"] not in saved.get("discovery_frontier", {})


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("instruction", [
    "Never submit forms.", "Do not type text.", "Do not enter anything.", "Do not enter a search query.",
    "Never send any search queries.", "Do not enter any queries.", "Search queries must not be entered.",
])
async def test_input_only_denial_preserves_a_separate_ordinary_link(client, target, instruction, method):
    # A server may render an inventory and accept a separate query on the same path.
    element = dict(SEARCH, form=dict(action=CATALOG["href"], method=method, search=True))
    decision, events, saved = await choose(client, target, GENERAL, element, CATALOG,
                                           success_criteria=["Use the inventory link. " + instruction])
    assert decision.decision == "NAVIGATE" and decision.url == CATALOG["href"]
    assert events == [CATALOG["href"]] and not saved.get("search_attempts")
