import json
import pytest
import httpx
from app.agent.policy_memory import preflight, available_elements
from app.agent.planning import classify_failure
from app.agent.budgeting import adaptive_budget
from app.agent.routing import select_route
from app.security import PolicyError
from app.agent.model import ModelClient, ModelProvidersUnavailable
from test_cloud_failover import cloud, Reply  # noqa: F401


async def test_policy_denial_is_durable_and_equivalent_destination_is_not_retried():
    memory, calls = {}, []
    async def denied(url):
        calls.append(url)
        raise PolicyError("robots.txt disallows this URL")
    with pytest.raises(PolicyError):
        await preflight(memory, "https://example.test/search?b=2&a=1", denied)
    memory = json.loads(json.dumps(memory))
    with pytest.raises(PolicyError, match="Known deterministic"):
        await preflight(memory, "https://example.test/search?a=1&b=2#fragment", denied)
    assert len(calls) == 1
    assert available_elements(memory, [{"href": "https://example.test/search?a=1&b=2"}, {"href": "https://example.test/article"}]) == [{"href": "https://example.test/article"}]
    assert classify_failure(PolicyError("robots.txt disallows this URL")) == "robots_restriction"
    assert classify_failure(PolicyError("Destination is outside the target allowlist")) == "authorization_restriction"
    assert classify_failure(TimeoutError("network timeout")) == "transient"


async def test_cached_authorization_denial_retains_its_failure_category():
    memory = {}
    async def denied(url):
        raise PolicyError("Destination is outside the target allowlist")
    for _ in range(2):
        with pytest.raises(PolicyError) as failure:
            await preflight(memory, "https://unauthorized.test/", denied)
        assert classify_failure(failure.value) == "authorization_restriction"


async def test_temporary_robots_outage_does_not_poison_destination():
    memory = {}
    url = "https://example.test/article"
    async def unavailable(url):
        raise PolicyError("robots.txt unavailable; crawl denied")
    with pytest.raises(PolicyError) as failure:
        await preflight(memory, url, unavailable)
    assert classify_failure(failure.value) == "transient"
    async def available(url):
        return url
    assert await preflight(memory, url, available) == url
    assert memory["policy_restrictions"] == {}


def test_discovery_frontier_excludes_equivalent_restricted_destinations():
    from types import SimpleNamespace
    from app.agent.discovery import observed_links, frontier_candidate, update_frontier
    url = "https://example.test/models?b=2&a=1"
    excluded = ["https://example.test/models?a=1&b=2"]
    policy = SimpleNamespace(check=lambda value: value)
    observation = {"url": "https://example.test/", "elements": [
        {"href": url, "role": "link", "name": "open source models", "actionable": True},
    ]}
    frontier = {url: {"url": url, "score": 10}}
    assert observed_links(observation, "open source models", policy, excluded=excluded) == []
    assert frontier_candidate(frontier, observation, policy, excluded) is None
    assert update_frontier(frontier, observation, "open source models", policy, excluded) == {}


@pytest.mark.parametrize("objective,options", [("list open source models", {}), ("submit a form", {"allow_form_input": True})])
def test_all_routes_have_finite_admission_limits(objective, options):
    options = {"mode": "autonomous", "max_tokens": 250000, "max_steps": 500, **options}
    route = select_route(objective, options)
    envelope = adaptive_budget(objective, route, options, started_at=100, duration=3600)
    assert 0 < envelope["max_model_calls"] <= 50
    if not options.get("allow_form_input"):
        assert envelope["max_tokens"] < 250000
    restored = adaptive_budget(objective, route, options, started_at=100, duration=7200, previous=envelope)
    assert restored["deadline"] == envelope["deadline"]


async def test_provider_attempts_are_bounded_including_fallback(cloud, monkeypatch):  # noqa: F811
    original, calls = httpx.AsyncClient, []
    def fail(request):
        calls.append(request.url.host)
        return httpx.Response(503)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(fail), **kw))
    client = ModelClient()
    client.provider_attempt_limit = 2
    with pytest.raises(ModelProvidersUnavailable, match="attempt budget"):
        await client.request("decide", {}, Reply, lambda *args: (1, 1))
    assert len(calls) == 2


async def test_cooldown_wait_does_not_reset_logical_inference_attempt_allowance():
    import time
    from types import SimpleNamespace
    from app.agent.runner import AgentRunner
    limits, admissions = [], []
    runner = object.__new__(AgentRunner)
    import asyncio
    runner.classification_account_lock = asyncio.Lock()
    runner.deadline = time.time() + 20
    runner.memory = {}
    runner.account = lambda *args: admissions.append(True) or (1, 1)
    async def notice(*args, **kwargs):
        pass
    runner.provider_notice = notice
    async def request(kind, payload, schema, account, image, **kwargs):
        remaining = runner.model.provider_attempt_limit
        limits.append(remaining)
        for _ in range(min(2, remaining)):
            await account(1, 1, 0, True, {"provider_index": 0})
        raise ModelProvidersUnavailable([{"provider": "fixture", "reason": "unavailable"}],
                                        retry_after=.001 if remaining else None)
    runner.model = SimpleNamespace(request=request)
    with pytest.raises(ModelProvidersUnavailable):
        await runner.ask_model("decide", {}, Reply)
    assert limits == [3, 1, 0] and len(admissions) == 3
