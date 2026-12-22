"""Owner constraints apply to original plans, retries and current controls."""
from dataclasses import replace

import pytest

from app.agent.contracts import Decision
from app.agent.discovery import read_search_permission, search_forbidden
from app.agent.planning import guard, initial_plan, interaction_options, specification
from app.agent.progress import canonical_url
from app.agent.read_proposals import ReadProposals
from app.security import Policy

OPTIONS = {"mode": "autonomous", "allow_search_input": True, "allow_form_input": True}
URL = "https://port.test/"
FIELD = dict(element_id="e1", tag="input", role="searchbox", name="Search", actionable=True, type="search")
OPENER = dict(element_id="e2", role="link", name="Open search", href=URL + "lookup", actionable=True)


def command(kind, **kwargs):
    return Decision(decision=kind, observation="Current", reason="Inspect", confidence=1,
                    expected_result="Results", **kwargs)


@pytest.mark.parametrize("restriction", [
    "Do not send search queries.",
    "Avoid running any site searches.",
    "Review without entering a search query.",
    "Do not use this site's search box.",
    "Don't use the website’s search form.",
    "You must not run a query.",
    "Do not type into any text fields.",
    "Without typing anything into input boxes.",
    "Never enter any data in the web form.",
    "No typing in fields.",
    "Never submit the search.",
    "Without sending queries.",
    "Avoid typing in this site's search field.",
    "Please do not enter anything into the website's forms.",
    "Never type.",
    "Do not input a query.",
    "Never use the site's own search feature.",
])
def test_negative_instructions_apply_before_selection_and_again_on_saved_plans(restriction):
    for objective, requirements in [(restriction, []), ("Find public tide charts.", [restriction])]:
        assert not read_search_permission(objective, OPTIONS, criteria=requirements)
        spec = specification(objective, requirements, OPTIONS, ["port.test"])
        assert not spec["permissions"]["read_search"]
        # Retrying a pre-fix plan must not turn a stale positive into a grant.
        spec["permissions"]["read_search"] = True
        assert interaction_options(spec, OPTIONS)["block_search"] is True
        for action in ("SEARCH", "TYPE"):
            with pytest.raises(PermissionError, match="Explicit task prohibition"):
                guard(initial_plan(spec, 10), command(action, target={"element_id": "e1"}, text="tide charts"),
                      {"elements": [FIELD]})


@pytest.mark.parametrize("restriction", [
    "Review without entering restricted premises.",
    "Do not enter the loading dock.",
    "Do not use this site's contact directory.",
    "Do not send receipts.",
    "Do not send messages via email.",
    "Do not download anything.",
    "Use the website's search feature.",
    "Find articles about avoiding typing injuries.",
    "Avoid including entries without a full description.",
])
def test_distinct_restrictions_do_not_ban_site_search(restriction):
    assert not search_forbidden("Find public tide charts.", [restriction])


def test_blocked_opener_action_is_checked_by_accessible_name():
    spec = specification("Find public tide charts.", ["Never use this site's search."], OPTIONS, [])
    for action in (command("CLICK", target={"element_id": "e2"}),
                   command("PRESS_KEY", target={"element_id": "e2"}, key="Enter")):
        with pytest.raises(PermissionError, match="Explicit task prohibition"):
            guard(initial_plan(spec, 10), action, {"elements": [OPENER]})
    assert guard(initial_plan(spec, 10), command("CLICK", target={"element_id": "e2"}),
                 {"elements": [{**OPENER, "name": "Search committee minutes"}]})


@pytest.mark.parametrize("mode", ["GET", "POST", "opener", "scripted"])
def test_denied_search_skips_only_the_ineligible_control_across_recovery_paths(mode):
    action = URL + "lookup"
    first = {**FIELD, "form": {"method": mode, "action": action, "search": True}}
    if mode == "opener":
        first = OPENER
    if mode == "scripted":
        first = FIELD
        action = URL
    approved = [{"url": action, "query_field": "q", "verified_read_only": True}] if mode == "POST" else []
    second = {**first, "element_id": "next"}
    if mode == "opener":
        second["href"] = URL + "other"
    else:
        second["form"] = {"method": "GET", "action": URL + "other", "search": True}
    reads = ReadProposals(objective="Find tide charts", policy=Policy(["port.test"]), read_search=True,
                         auto_search=True, title_lookup=False, approved_posts=approved, attempts=(),
                         openers=(), alternative=lambda page: None)
    page = {"url": URL, "elements": [first, second]}
    assert reads.general(page, {}, set)[0].target.element_id == first["element_id"]
    retry = replace(reads, restrictions=frozenset({canonical_url(action + "#section")}))
    for method in (lambda: retry.general(page, {}, set), lambda: retry.blocked(page),
                   lambda: retry.after_research(page, final=False, complex_plan=False, has_evidence=False)):
        assert method()[0].target.element_id == "next"
    assert retry.blocked({"url": URL, "elements": [first]}) == (None, None)
    assert page["elements"] == [first, second] and retry.attempts == () and retry.openers == ()


@pytest.mark.parametrize("text", [
    "Please do not put any text in a search box.",
    "Do not use filters or search features.",
    "Do not paste or type anything.",
    "Using the site search is prohibited.",
    "Search queries are forbidden.",
    "Accessing site search is not permitted.",
    "Never access the search bar.",
    "Do not send any text to the search endpoint.",
    "Do not paste a query into this site's search bar.",
    "Don't submit any text via a site search.",
    "Site search must not be used.",
    "Do not use a form or send queries.",
    "Running a search is not allowed.",
])
def test_active_coordinated_and_passive_prohibitions(text):
    assert search_forbidden("Find tide charts.", [text])


@pytest.mark.parametrize("text", [
    "Do not include any search results in the report.",
    "Never send mail or text messages.",
    "Avoid any data downloads.",
    "Do not include search terms in the report.",
    "Search the rules. Downloading is forbidden.",
    "Find when applications are prohibited.",
    "Search queries are not forbidden.",
])
def test_statement_about_something_else_preserves_lookup(text):
    assert read_search_permission("Find tide charts.", OPTIONS, criteria=[text])


@pytest.mark.parametrize("kind", ["NAVIGATE", "OPEN_TAB"])
def test_a_known_site_search_cannot_be_activated_by_url(kind):
    target = {**OPENER, "href": URL + "tools?b=2&a=1"}
    spec = specification("Find tide charts.", ["Do not open site search."], OPTIONS, [])
    with pytest.raises(PermissionError, match="Explicit task prohibition"):
        guard(initial_plan(spec, 10), command(kind, url=URL + "tools?a=1&b=2#new"), {"elements": [target]})
    assert guard(initial_plan(spec, 10), command(kind, url=URL + "other"), {"elements": [target]})


async def test_prohibited_form_and_opener_remain_nonavailable_after_restore():
    import json
    from app.agent.policy_memory import restrict_search_destinations, preflight
    from app.security import PolicyError

    spec = specification("Find public tide charts.", ["Never open the site search."], OPTIONS, [])
    field = {**FIELD, "form": {"action": URL + "find", "method": "GET"}}
    private = {**OPENER, "href": URL + "open?token=placeholder"}
    memory = {}
    restrict_search_destinations(memory, spec, {"elements": [OPENER, field, private]})
    restored = json.loads(json.dumps(memory))
    assert "placeholder" not in str(restored)

    async def forbidden(url):
        raise AssertionError("The owner's directive precludes the request")

    for url in (OPENER["href"], field["form"]["action"], private["href"]):
        with pytest.raises(PolicyError):
            await preflight(restored, url, forbidden)
    assert "placeholder" not in str(restored)


def test_restrictions_never_replace_an_existing_policy_denial_or_grow_unbounded():
    from app.agent.policy_memory import restrict_search_destinations, MAX_RESTRICTIONS
    from app.security import PolicyError

    spec = specification("Find public tide charts.", ["Do not use site search."], OPTIONS, [])
    memory = {"policy_restrictions": {OPENER["href"]: "robots_restriction"}}
    with pytest.raises(PolicyError, match="registry exhausted"):
        restrict_search_destinations(memory, spec, {"elements": [
            OPENER, *[{**OPENER, "href": URL + str(n)} for n in range(MAX_RESTRICTIONS)]
        ]})
    assert len(memory["policy_restrictions"]) == MAX_RESTRICTIONS
    assert memory["policy_restrictions"][OPENER["href"]] == "robots_restriction"
