"""A closing interception channel must not release a blocked request to the network."""

import time

import pytest

from app.agent.adaptive import read_scope
from app.db import Job, transaction
from app.jobs import claim
from app.worker import execute
from test_adaptive_inventory import OBJECTIVE, fixture_server, observed_site  # noqa: F401


@pytest.fixture(params=["chromium", "webkit", "firefox"])
def channel(client, target, observed_site, request):  # noqa: F811
    changes = {k: target[k] for k in ("name", "base_url", "allowed_domains", "configuration")}
    changes.update(base_url=target["base_url"] + "copper", authorized=True)
    changes["configuration"] = {
        **target["configuration"],
        "browser": request.param,
        "max_duration_seconds": 100,
        "screenshots": False,
    }
    assert client.patch("/api/websites/" + target["id"], json=changes).status_code == 200
    return observed_site


@pytest.mark.browser
@pytest.mark.parametrize("delay", [0.65, 0.45, 0.75])
async def test_cancel_while_an_interception_is_still_pending(client, target, channel, monkeypatch, delay):  # noqa: F811
    pending = []
    previous = read_scope.check_fetch

    def cancel(runner, url):
        if runner.read_ticket[1]:
            with transaction() as db:
                db.get(Job, runner.id).cancel_requested = True
            pending.append(url)
            time.sleep(delay)  # Hold the route open past the worker's cancellation check.
        return previous(runner, url)

    monkeypatch.setattr(read_scope, "check_fetch", cancel)
    req = client.post(
        "/api/agent/tasks",
        json=dict(website_id=target["id"], objective=OBJECTIVE, adaptive=True, mode="autonomous", max_steps=5),
    )
    assert req.status_code == 201, req.text
    await execute(*claim())
    assert len(pending) == 1
    assert channel[1] == [("GET", "/copper")]
    with transaction() as db:
        job = db.get(Job, req.json()["id"])
        assert job.status == "cancelled"
        assert job.pages_visited == 1


@pytest.mark.browser
async def test_native_fetch_cannot_run_when_interception_drops(client, target, channel, monkeypatch):  # noqa: F811
    from app.agent.navigation import Documents

    released = []

    async def lose_intercept(documents, route):
        released.append(route.request.url)
        # Simulate the engine releasing a paused request during shutdown.
        # No call to check_fetch and no page debit were made.
        await route.continue_()

    monkeypatch.setattr(Documents, "read", lose_intercept)
    req = client.post(
        "/api/agent/tasks",
        json=dict(website_id=target["id"], objective=OBJECTIVE, adaptive=True, mode="autonomous", max_steps=2),
    )
    assert req.status_code == 201
    await execute(*claim())
    assert released
    assert channel[1] == []
    with transaction() as db:
        job = db.get(Job, req.json()["id"])
        assert job.status != "completed"
        assert job.pages_visited == 0


@pytest.mark.browser
@pytest.mark.parametrize("current", [None, "reconfigured"])
async def test_documents_preserve_browser_identity_and_cleared_state(client, target, channel, monkeypatch, current):
    from app.fixture import app
    from starlette.responses import HTMLResponse
    from starlette.routing import Route

    observed = []
    pages, _ = channel

    async def serve(request):
        observed.append(
            (
                request.headers.get("x-adbot-automation"),
                request.headers.get("x-adbot-session"),
                request.headers.get("user-agent"),
                request.cookies.get("layout"),
            )
        )
        if len(observed) == 1:
            update = current or "; Max-Age=0"
            response = HTMLResponse(
                pages[request.url.path] + f'<script>document.cookie="layout={update}; Path=/"</script>'
            )
            response.set_cookie("layout", "obsolete")
            return response
        return HTMLResponse(pages[request.url.path])

    monkeypatch.setattr(app.router, "routes", [Route(path, serve) for path in pages] + app.router.routes)
    req = client.post(
        "/api/agent/tasks",
        json=dict(website_id=target["id"], objective=OBJECTIVE, adaptive=True, mode="autonomous", max_steps=5),
    )
    assert req.status_code == 201
    await execute(*claim())
    assert len(observed) == 3
    assert all(a == "true" and b == req.json()["id"] and ua for a, b, ua, _ in observed)
    assert len({ua for _, _, ua, _ in observed}) == 1
    assert [v for _, _, _, v in observed] == [None, current, current]


@pytest.mark.parametrize("body,proxy", [(b"unexpected", "http://127.0.0.1:1"), (None, None)])
async def test_inspection_has_no_implicit_network_path(body, proxy):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.agent.navigation import Documents
    from app.security import PolicyError

    url = "https://sample.invalid/"
    frame = object()
    gate = asyncio.Event()
    gate.set()
    runner = SimpleNamespace(
        options={"adaptive": True},
        gate=gate,
        permitted=AsyncMock(),
        proxy=proxy,
        cfg={"navigation_timeout_ms": 1000},
    )
    port = Documents(runner)
    port._document_headers = AsyncMock(return_value={})
    port.pending[frame] = {"source": url, "deadline": time.monotonic() + 1}
    route = SimpleNamespace(
        request=SimpleNamespace(frame=frame, method="GET", url=url, post_data_buffer=body),
        fetch=AsyncMock(),
        continue_=AsyncMock(),
    )
    with pytest.raises(PolicyError):
        await port.read(route)
    route.continue_.assert_not_awaited()
    route.fetch.assert_not_awaited()


@pytest.mark.parametrize("changed", ["origin", "session", "frame", "supplied"])
async def test_provisional_headers_never_replay_another_context(changed):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.agent.navigation import Documents

    url = "https://local.invalid/index"
    current = {"cookie": "view=small"} if changed == "supplied" else {}
    fields = AsyncMock(return_value=current.copy())
    context = SimpleNamespace(cookies=AsyncMock())
    page = SimpleNamespace(context=context, url="https://foreign.invalid/from" if changed == "origin" else url)
    frame = SimpleNamespace(page=page)
    page.main_frame = frame if changed != "frame" else object()
    request = SimpleNamespace(frame=frame, url=url, all_headers=fields)
    transport = Documents(SimpleNamespace(options={"session_persistence": changed == "session"}))
    assert await transport._document_headers(request) == current
    context.cookies.assert_not_awaited()
