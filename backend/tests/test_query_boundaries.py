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
