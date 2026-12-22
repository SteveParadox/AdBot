"""An observed GET field is a submission channel even without the form gesture."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent.planning import guard, initial_plan, specification
from app.agent.policy_memory import available_elements, preflight, restrict_search_destinations
from app.security import PolicyError
from test_environment_intelligence import lab, read  # noqa: F401
from test_search_constraints import OPTIONS, command

BASE = "https://port.test/catalog"
DOC = f"""
<form action="{BASE}" method="GET">
  <label>Filter<input type="search" name="district+code"></label>
  <input type="hidden" name="edition" value="current">
</form>
<a href="{BASE}?district%2Bcode=west">View</a>
<a href="{BASE}?edition=current">Browse</a>
"""
RULE = "Do not send any search queries."


@pytest.mark.browser
@pytest.mark.parametrize("rule", [RULE, "Never open the site search."])
async def test_observed_channel_at_selection_preflight_and_delivery(lab, rule):  # noqa: F811
    observation = await read(lab, DOC)
    spec = specification("Find flight routes.", [rule], OPTIONS, ["port.test"])
    state = initial_plan(spec, 10)
    memory = {}
    restrict_search_destinations(memory, spec, observation)
    restored = json.loads(json.dumps(memory))
    lab.memory = restored
    for view in (observation, restored):
        assert "district+code" not in json.dumps(view)
    choices = [e for e in observation["elements"] if e["role"] == "link"]
    assert [e["name"] for e in available_elements(restored, choices)] == ["Browse"]
    submitter = next(e for e in choices if e["name"] == "View")
    for proposal in [command("CLICK", target={"element_id": submitter["element_id"]}),
                     command("PRESS_KEY", key="Enter", target={"element_id": submitter["element_id"]})]:
        with pytest.raises(PermissionError):
            guard(state, proposal, observation)

    blocked = [
        BASE + "?district%2Bcode=west", BASE + "?edition=current&d%69strict%2bcode=west",
        BASE + "?district%2Bcode=&district%2Bcode=east", "https://port.test:443/catalog?district%2Bcode=n",
    ]
    allowed = [BASE + "?edition=current", BASE + "ue?district%2Bcode=x",
               BASE + "?district+code=x", BASE + "?other=district%2Bcode"]
    (allowed if rule == RULE else blocked).extend([BASE, BASE + "#district%2Bcode=x"])
    lab.runner.policy = SimpleNamespace(check=lambda *a, **kw: None)
    lab.documents.read = AsyncMock()
    lab.documents.resource = AsyncMock()
    permitted = AsyncMock()
    for url in blocked:
        for kind in ("OPEN_TAB", "NAVIGATE"):
            with pytest.raises(PermissionError):
                guard(state, command(kind, url=url), observation)
        with pytest.raises(PolicyError):
            await preflight(restored, url, permitted)
        for navigation in (True, False):
            req = SimpleNamespace(url=url, method="GET", is_navigation_request=lambda: navigation)
            route = SimpleNamespace(request=req, abort=AsyncMock())
            await lab.route(route)
            route.abort.assert_awaited_once_with("blockedbyclient")
    permitted.assert_not_called()
    lab.documents.read.assert_not_called()
    lab.documents.resource.assert_not_called()
    for url in allowed:
        guard(state, command("NAVIGATE", url=url), observation)
        await preflight(restored, url, permitted)
    assert permitted.await_count == len(allowed)


@pytest.mark.browser
async def test_explicit_scope_and_form_method_remain_independent(lab):  # noqa: F811
    target = BASE + "?district%2Bcode=south"
    for method, criteria in (("GET", []), ("POST", [RULE]), ("GET", ["Never send emails."])):
        observation = await read(lab, DOC.replace('method="GET"', f'method="{method}"'))
        spec = specification("Find flight routes.", criteria, OPTIONS, ["port.test"])
        memory = {}
        restrict_search_destinations(memory, spec, observation)
        guard(initial_plan(spec, 10), command("NAVIGATE", url=target), observation)
        permitted = AsyncMock()
        await preflight(memory, target, permitted)
        permitted.assert_awaited_once_with(target)


@pytest.mark.browser
@pytest.mark.parametrize("method", ["POST", "GET"])
async def test_submitter_uses_only_its_associated_fields(lab, method):  # noqa: F811
    html = f"""
    <form action="{BASE}" method="{method}" id="list">
      <input type="search" name="match">
      <button formaction="{BASE}/sale" formmethod="post">Send</button>
    </form>
    <button form="list" formaction="{BASE}/maps" formmethod="get">Locate</button>
    <form action="{BASE}/other"><input name="near" type="search"></form>
    """
    observation = await read(lab, html)
    spec = specification("Find routes.", [RULE], OPTIONS, ["port.test"])
    memory = {}
    restrict_search_destinations(memory, spec, observation)
    assert "query_parameter" not in json.dumps(observation)
    allowed = ["/sale?match=west", "/other?match=west", "/maps?near=east", "/maps?page=2"]
    denied = ["/maps?match=west", "/other?near=east"]
    (denied if method == "GET" else allowed).append("?match=west")
    for suffix in denied:
        with pytest.raises(PolicyError):
            await preflight(memory, BASE + suffix, AsyncMock())
    for suffix in allowed:
        await preflight(memory, BASE + suffix, AsyncMock())


@pytest.mark.browser
async def test_discovery_avoids_reintroducing_a_denied_link_after_replanning(lab):  # noqa: F811
    from app.agent.runner import AgentRunner
    from app.security import Policy

    document = DOC.replace(">View<", ">Flight routes directory<").replace(">Browse<", ">Flight routes catalog<")
    observation = await read(lab, document)
    observation["url"] = "https://port.test/"
    item = object.__new__(AgentRunner)
    item.policy, item.memory, item.objective = Policy(["port.test"]), {}, "List flight routes"
    spec = specification(item.objective, [RULE], OPTIONS, ["port.test"])
    restrict_search_destinations(item.memory, spec, observation)
    item.remember_discovery(observation)
    assert set(item.memory["discovery_frontier"]) == {BASE + "?edition=current"}


def test_nested_frame_owners_and_registry_bounds():
    from app.agent.policy_memory import MAX_RESTRICTIONS, observed_query_keys, query_restricted

    def field(frame, parameter):
        return {"query_owner": 8, "frame": {"id": frame}, "query_parameter": parameter,
                "form": {"action": BASE + "/" + frame, "method": "GET"}}

    spec = specification("Find maps.", [RULE], OPTIONS, ["port.test"])
    keys = observed_query_keys([field("a", "city"), field("b", "sector")])
    memory = {}
    restrict_search_destinations(memory, spec, {"search_query_keys": keys})
    assert query_restricted(memory, BASE + "/a?city=north")
    assert not query_restricted(memory, BASE + "/b?city=north")
    assert not query_restricted(memory, "mailto:office@example.test?subject=city")
    excess = observed_query_keys(field("c", f"field{n}") for n in range(1000))
    assert len(excess) == MAX_RESTRICTIONS + 1
    with pytest.raises(PolicyError, match="registry exhausted"):
        restrict_search_destinations(memory, spec, {"search_query_keys": excess})
    assert memory["search_query_keys"] == keys


@pytest.mark.browser
async def test_observation_registers_restrictions_before_next_plan_or_checkpoint(lab):  # noqa: F811
    # Post-action and expanded observations may be checkpointed before
    # prepare_plan runs. Use today's owner instructions, not a previous plan.
    lab.runner.objective = "Find routes."
    lab.runner.options = {"success_criteria": [RULE]}
    lab.runner.screenshot = AsyncMock(return_value=None)
    lab.memory["planning"] = {"specification": {"objective": "Search all listings.", "success_criteria": []}}
    url = BASE + "?district%2Bcode=west"
    lab.memory["discovery_frontier"] = {url: {"url": url}}
    await lab.page.set_content(DOC)
    await lab.observe()
    restored = json.loads(json.dumps(lab.memory))
    assert not restored["discovery_frontier"]
    transport = AsyncMock()
    with pytest.raises(PolicyError):
        await preflight(restored, url, transport)
    transport.assert_not_called()
