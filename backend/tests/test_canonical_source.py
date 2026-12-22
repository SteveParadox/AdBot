"""Narrow evidence for a named read with a single controlled document hop."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent import source_scope
from app.agent.controller import Controller
from app.agent.discovery import requested_link
from app.agent.navigation import Documents
from app.db import AgentStep, AgentTask, PageVisit, transaction
from app.security import Policy
from test_agent import agent_config, new_task  # noqa: F401


OBJECTIVE = "Open the Clear Grove archive page. What is the elevation of Clear Grove?"
REQUESTED = "https://records.test/archive/Clear-Grove"
FINAL = REQUESTED + "/"
QUOTE = "Clear Grove has an elevation of 137 metres."
POLICY = Policy(["records.test"])


def scenario():
    before = dict(url="https://records.test/", title="Archive", http_status=200, elements=[
        dict(ordinary_link=True, href=REQUESTED, role="link", actionable=True, visible=True, name="Clear Grove"),
    ])
    after = dict(url=FINAL, title="Archive", http_status=200, research_chunks=[dict(heading="Clear Grove", quote=QUOTE)])
    name = source_scope.required_source(OBJECTIVE)
    decision = requested_link(before, name, POLICY, ())
    assert decision.url == REQUESTED
    memory = {"planning": {"specification": {"objective": OBJECTIVE}}}
    assert source_scope.expect_link(memory, decision.url)
    assert not source_scope.observe(memory, name, before)
    return name, before, after, memory


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
async def test_one_controlled_read_can_confirm_the_independently_named_source(status):
    name, before, after, memory = scenario()
    controller = await navigate([REQUESTED, FINAL], status=status)
    assert source_scope.bind_link(memory, before, after, 6, REQUESTED, name=name,
                                  redirect=controller.source_redirect(REQUESTED, after))
    assert source_scope.observe(memory, name, after)
    assert source_scope.selection_context(memory, name, after, QUOTE)["source_title"] == "Archive"
    assert controller.source_redirect(REQUESTED, after) is None
    assert not source_scope.observe(memory, name, before)


async def test_live_question_keeps_the_empty_index_checkpoint_and_requires_fresh_evidence():
    name, before, after, memory = scenario()
    spec = memory["planning"]["specification"]
    spec["objective"] = OBJECTIVE.replace("elevation", "current elevation")
    assert not source_scope.observe(memory, name, before)
    assert memory["source_anchor"]["current"] == []
    controller = await navigate([REQUESTED, FINAL])
    assert source_scope.bind_link(memory, before, after, 6, REQUESTED, name=name,
                                  redirect=controller.source_redirect(REQUESTED, after))
    assert source_scope.observe(memory, name, after)
    row = dict(url=FINAL, quote=QUOTE, **source_scope.selection_context(memory, name, after, QUOTE))
    assert source_scope.supported(spec, memory, [row])
    assert source_scope.observe(memory, name, {**after, "research_chunks": []})
    assert not source_scope.supported(spec, memory, [row])


async def navigate(chain, status=302):
    """Drive the real navigation ownership checks with an in-memory Playwright transport."""
    page = SimpleNamespace(main_frame=object(), url="https://records.test/")
    runner = SimpleNamespace(cfg={"navigation_timeout_ms": 5000}, policy=POLICY,
                             permitted=AsyncMock(side_effect=POLICY.check))
    controller = object.__new__(Controller)
    controller.page, controller.runner = page, runner
    controller.documents = Documents(runner)
    controller.active = "test"
    controller.tabs = {"test": {"history": [], "page": page}}
    from contextlib import nullcontext
    controller.engine = SimpleNamespace(phase=lambda *a, **kw: nullcontext())

    async def goto(url, **kw):
        index = [item.split("#", 1)[0] for item in chain].index(url)
        redirect = index + 1 < len(chain)
        headers = {"location": chain[index + 1]} if redirect else {}
        response = SimpleNamespace(url=url, status=status if redirect else 200, headers=headers,
                                   dispose=AsyncMock())
        request = SimpleNamespace(frame=page.main_frame, url=url, method="GET")
        route = SimpleNamespace(request=request, fulfill=AsyncMock(), fetch=AsyncMock(return_value=response))
        await controller.documents.read(route)
        route.fetch.assert_awaited_once()
        assert route.fetch.await_args.kwargs["max_redirects"] == 0
        if redirect:
            assert route.fulfill.await_args.kwargs["status"] == 204
            return None
        page.url = url
        controller.tabs["test"]["last_response"] = response
        return response

    async def visit(current, url):
        await controller.goto_document(url)
        return [], 21, None

    page.goto = goto
    runner.visit = visit
    await controller.navigate(chain[0])
    return controller


@pytest.mark.parametrize("change", [
    "extra_hop", "missing_proof", "missing_status", "history", "replacement", "query", "different_path",
    "different_origin", "other_edition", "missing_anchor", "error", "partial", "denied", "fragment",
])
async def test_similar_paths_alone_never_create_an_alias(change):
    name, before, after, memory = scenario()
    if change == "missing_anchor":
        memory.pop("source_anchor")
    elif change == "denied":
        memory["policy_restrictions"] = {FINAL: True}
    elif change == "error":
        after["http_status"] = 404
    elif change == "partial":
        after["http_status"] = 206
    elif change == "missing_status":
        after.pop("http_status")
    elif change == "different_origin":
        after["url"] = FINAL.replace("records.test", "other.test")
    elif change == "different_path":
        after["url"] = FINAL.replace("/archive/", "/volumes/archive/")
    elif change == "other_edition":
        after["title"] = "Clear Grove revised"
    elif change == "query":
        after["url"] += "?rev=1"
    elif change == "fragment":
        after["url"] += "#other"
    chain = [REQUESTED, after["url"]]
    if change == "fragment":
        after["url"] = FINAL  # Navigation strips the fragment before its second GET.
    if change == "extra_hop":
        chain.insert(1, "https://records.test/elsewhere")
    if change == "history":
        chain = [REQUESTED]
    if change == "different_origin":
        from app.security import PolicyError
        with pytest.raises(PolicyError):
            await navigate(chain)
        return
    controller = await navigate(chain)
    if change == "history":
        controller.page.url = FINAL
    elif change == "replacement":
        controller.tabs["test"]["last_response"] = SimpleNamespace(url=FINAL, status=200)
    redirect = None if change == "missing_proof" else controller.source_redirect(REQUESTED, after)
    assert not source_scope.bind_link(memory, before, after, 6, REQUESTED, name=name, redirect=redirect)
    assert "link_step" not in memory.get("source_anchor", {})
    if change != "missing_anchor":
        assert not source_scope.observe(memory, name, after)


@pytest.mark.usefixtures("agent_config")
def test_publication_replays_redirect_against_job_owned_visit_and_observed_step(client, target):
    name, before, after, memory = scenario()
    job_id = new_task(client, target, OBJECTIVE, mode="autonomous", allow_form_input=False)["id"]
    with transaction() as session:
        task = session.get(AgentTask, job_id)
        visit = PageVisit(job_id=job_id, requested_url=REQUESTED, final_url=FINAL, http_status=200,
                          navigation_duration_ms=1)
        step = AgentStep(job_id=job_id, number=1, status="succeeded", observation=before,
                         decision={"decision": "NAVIGATE", "url": REQUESTED})
        session.add_all([step, visit])
        session.flush()
        redirect = {"visit": visit.id, "status": 301}
        step.outcome = dict(after_url=FINAL, source_redirect=redirect, evidence_observation=after)
        assert source_scope.bind_link(memory, before, after, step.id, REQUESTED, name=name, redirect=redirect)
        assert source_scope.observe(memory, name, after)
        task.memory = memory
        evidence = dict(url=FINAL, step_id=step.id, quote=QUOTE,
                        **source_scope.selection_context(memory, name, after, QUOTE))
        runner = SimpleNamespace(policy=POLICY, verified_result={"evidence": [evidence]})

        def accepted():
            session.flush()
            return source_scope.confirmed(session, task, runner)

        assert accepted()
        original = step.outcome
        for corruption in [dict(source_redirect=None), dict(source_redirect={**redirect, "status": 302}),
                           dict(after_url=REQUESTED), dict(evidence_observation={**after, "http_status": 206})]:
            step.outcome = {**original, **corruption}
            assert not accepted()
        step.outcome = original
        visit.error = "timeout"
        assert not accepted()
        visit.error = None
        visit.final_url = REQUESTED
        assert not accepted()
        visit.final_url = FINAL
        runner.policy = Policy(["records.test"], {"excluded_patterns": [FINAL]})
        assert not accepted()
        runner.policy = POLICY
        assert accepted()
        session.delete(visit)
        assert not accepted()


@pytest.mark.parametrize("redirected", [False, True])
@pytest.mark.parametrize("title,heading", [("North Meadow", "North Meadow"), ("Archive", "North Meadow"),
                                           ("Clear Grove", "North Meadow"),
                                           ("North Meadow", ""), ("Archive", "")])
def test_requested_slug_without_rendered_identity_is_not_a_source(redirected, title, heading):
    name, before, after, memory = scenario()
    after.update(title=title, research_chunks=[dict(heading=heading, quote="North Meadow is at 95 metres.")])
    if not redirected:
        after["url"] = REQUESTED
    source_scope.bind_link(memory, before, after, 1, REQUESTED, name=name, redirect={"visit": 2, "status": 308})
    assert not source_scope.observe(memory, name, after)


@pytest.mark.parametrize("quote,expected", [
    ("North Meadow was surveyed in 1975.", False),
    ("North Meadow was surveyed before Clear Grove in 1975.", False),
    ("Clear Grove was surveyed in 1975. North Meadow was surveyed in 1976.", False),
    ("North Meadow began operations in 1975.", False),
    ("North Meadow opens in 1975.", False),
    ("North Meadow elevation: 1975 metres.", False),
    ("North Meadow built in 1975.", False),
    ("North Meadow's opening year: 1975", False),
    ("Clear Grove's opening year: 1975", True),
    ("Clear Grove began operations in 1975.", True),
    ("North Meadow opened in 1975.", False),
    ("Clear Grove North was surveyed in 1975.", False),
    ("Clear Grove was surveyed in 1975.", True),
    ("It was surveyed in 1975.", True),
    ("Surveyed: 1975", True),
])
def test_pronoun_question_requires_consistent_actor_even_under_matching_title_and_heading(quote, expected):
    _, before, after, memory = scenario()
    spec = memory["planning"]["specification"]
    spec["objective"] = "Visit Clear Grove. When was it surveyed?"
    name = source_scope.required_source(spec["objective"])
    after.update(url=REQUESTED, title="Clear Grove", research_chunks=[dict(heading="Clear Grove", quote=quote)])
    source_scope.bind_link(memory, before, after, 1, REQUESTED, name=name)
    assert source_scope.observe(memory, name, after)
    row = dict(url=REQUESTED, quote=quote, **source_scope.selection_context(memory, name, after, quote))
    assert source_scope.supported(spec, memory, [row]) is expected
    assert not source_scope.supported(spec, memory, [{**row, "heading": "North Meadow"}])


@pytest.mark.parametrize("quote,heading,expected", [
    ("Clear Grove's annex opened in 1975.", "Clear Grove", False),
    ("It replaced North Meadow, which opened in 1975.", "Clear Grove", False),
    ("Clear Grove downstream branch opened in 1975.", "Clear Grove", False),
    ("He opened in 1975.", "Clear Grove", False),
    ("Opening Year: North Meadow opened in 1975.", "Clear Grove", False),
    ("Opened: North Meadow opened in 1975.", "Clear Grove", False),
    ("Opened: 1975 for North Meadow", "Clear Grove", False),
    ("Opened: 1975", "Clear Grove", True),
    ("It opened in 1975.", "Clear Grove", True),
    ("Norwich opens in 1975.", "Clear Grove", False),
    ("north meadow opens in 1975.", "Clear Grove", False),
    ("Opening Year: 1975", "Clear Grove", True),
    ("Opening Date: 8 March 1975", "Clear Grove", True),
    ("North Meadow opening date: 1975", "Clear Grove", False),
    ("Clear Grove opened in 1975.", "Technical Details", True),
    ("Clear Grove was opened in 1975.", "Site Information", True),
])
def test_named_actor_or_bound_field_is_required(quote, heading, expected):
    _, before, after, memory = scenario()
    spec = memory["planning"]["specification"]
    spec["objective"] = "Visit Clear Grove. When was it opened?"
    name = source_scope.required_source(spec["objective"])
    after.update(url=REQUESTED, title="Clear Grove", research_chunks=[dict(heading=heading, quote=quote)])
    source_scope.bind_link(memory, before, after, 1, REQUESTED, name=name)
    assert source_scope.observe(memory, name, after)
    row = dict(url=REQUESTED, quote=quote, **source_scope.selection_context(memory, name, after, quote))
    assert source_scope.supported(spec, memory, [row]) is expected
