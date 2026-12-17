"""Synthetic loopback redirects through the job's real egress proxy."""

import asyncio
from collections import Counter
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import AsyncMock

import httpx
from playwright.async_api import Error as BrowserError, async_playwright
import pytest

from app.agent.contracts import Decision
from app.agent.controller import Controller
from app.agent.navigation import Documents
from app.config import settings
from app.egress import egress_proxy
from app.security import Policy, PolicyError


@pytest.fixture
async def redirects(monkeypatch):
    pages, calls = {}, Counter()

    class Site(BaseHTTPRequestHandler):
        def dispatch(self):
            path = urlsplit(self.path).path
            calls[self.command, path] += 1
            code, extras, content = pages.get(path, (404, {}, "missing"))
            if callable(content):
                content = content(self.headers)
            self.send_response(code)
            for key, value in extras.items():
                for part in value if isinstance(value, list) else [value]:
                    self.send_header(key, part)
            if "Content-Type" not in extras:
                self.send_header("Content-Type", "text/html; charset=UTF-8")
            self.end_headers()
            self.wfile.write(content.encode() if isinstance(content, str) else content)

        do_POST = do_GET = dispatch

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        monkeypatch.setattr(settings(), "fixture_port", server.server_port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        pages["/"] = (200, {}, "<main>Home</main>")
        pages["/allowed"] = (200, {}, "<main>Open for collection.</main>")
        pages["/excluded"] = (200, {}, "<main>Excluded</main>")
        pages["/hop"] = (302, {"Location": "/allowed"}, "")
        pages["/deny"] = (302, {"Location": "/excluded"}, "")
        cfg = {"navigation_timeout_ms": 3000, "excluded_patterns": [origin + "/excluded*"]}
        policy = Policy(["127.0.0.1"], cfg)
        try:
            def allow(method, url):
                return controller.allow_proxy_method(method, url)

            async with egress_proxy(policy, allow) as proxy, async_playwright() as playwright:
                browser = await playwright.chromium.launch(
                    proxy={"server": proxy}, args=["--proxy-bypass-list=<-loopback>"],
                )
                try:
                    context = await browser.new_context(service_workers="block")
                    page = await context.new_page()
                    runner = SimpleNamespace(cfg=cfg, policy=policy, proxy=proxy, visit=AsyncMock(), reserve_effect=AsyncMock(),
                                             permitted=AsyncMock(side_effect=policy.check))
                    controller = Controller(runner, context, page, {})
                    await context.route("**/*", controller.route)
                    yield controller, origin, pages, calls
                finally:
                    await browser.close()
        finally:
            server.shutdown()
            thread.join()


async def open_control(controller, *, expected="Open for collection."):
    page = controller.page
    observation = await controller.observer.observe(page, controller.active, "Check availability")
    entry = next(e for e in observation["elements"] if e["role"] in ("button", "link"))
    decision = Decision(decision="CLICK", target={"element_id": entry["element_id"]}, confidence=1,
                        observation="Availability", reason="Open the status page", expected_result="Status",
                        expected_text=expected)
    return await controller.act(decision, {"allow_form_input": False})


@pytest.mark.browser
@pytest.mark.parametrize("html", [
    '<a href="/hop">Check</a>',
    '<button onclick="location.href=\'/hop\'">Check</button>',
    '<form action="/hop" method="get"><button>Check</button></form>',
])
async def test_activation_follows_read_chain_in_own_page(redirects, html):
    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, html)
    pages["/hop"] = (307, {"Location": "/again"}, "")
    pages["/again"] = (303, {"Location": "allowed"}, "")
    pages["/allowed"] = (200, {}, """
        <script>fetch('/write',{method:'POST'}).catch(()=>{}).finally(()=>{
            document.body.textContent = 'Open for collection.'
        })</script><main>Please wait</main>""")
    await ctrl.goto_document(origin + "/")
    result = await open_control(ctrl)
    assert result["interaction"]["verified"]
    assert ctrl.page.url == origin + "/allowed"
    assert ctrl.tabs["t1"]["last_response"].url == ctrl.page.url
    assert ctrl.tabs["t1"]["last_response"].status == 200
    assert "Open for collection." in await ctrl.page.inner_text("body")
    assert not ctrl.documents.pending
    assert not ctrl.documents.active
    assert not ctrl.mutation and not ctrl.egress_grant
    ctrl.runner.reserve_effect.assert_not_called()
    assert all(calls["GET", path] == 1 for path in ["/", "/hop", "/again", "/allowed"])
    assert not any(method != "GET" for method, _ in calls)


@pytest.mark.browser
async def test_redirect_dead_end_never_receives_control_authority(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, '<a href="/hop">Check</a>')
    pages["/hop"] = (302, {"Location": "/deny"}, "")
    ctrl.engine.timeout_ms = 800
    await ctrl.goto_document(origin + "/")
    with pytest.raises((ValueError, BrowserError)):
        await open_control(ctrl)
    assert not ctrl.documents.active and not ctrl.documents.pending
    assert calls["GET", "/hop"] == calls["GET", "/deny"] == 1
    assert not calls["GET", "/excluded"]
    await ctrl.goto_document(origin + "/")
    pages["/hop"] = (301, {"Location": "/hop"}, "")
    with pytest.raises((ValueError, BrowserError)):
        await open_control(ctrl)
    assert calls["GET", "/hop"] == 2
    assert not ctrl.documents.active and not ctrl.documents.pending


@pytest.mark.browser
async def test_no_content_does_not_relabel_an_old_page(redirects):
    ctrl, origin, pages, _ = redirects
    pages["/allowed"] = (204, {}, "")
    initial = await ctrl.goto_document(origin + "/")
    with pytest.raises((ValueError, BrowserError)):
        await ctrl.goto_document(origin + "/hop")
    assert ctrl.page.url == initial.url
    assert ctrl.tabs["t1"]["last_response"].url == initial.url
    assert ctrl.tabs["t1"]["last_response"].status == 200
    assert not ctrl.documents.pending


async def test_cancelled_activation_cannot_start_a_late_navigation():
    started, release = asyncio.Event(), asyncio.Event()

    async def permitted(url):
        started.set()
        await release.wait()
        return url

    docs = Documents(SimpleNamespace(cfg={"navigation_timeout_ms": 1000}, permitted=permitted))
    frame = object()
    page = SimpleNamespace(main_frame=frame, url="https://site.invalid/", goto=AsyncMock())
    ctrl = SimpleNamespace(page=page, engine=SimpleNamespace(dispatch_started=True), dispatched_write=None,
                           search_scope=None, egress_grant=None, mutation={"method": None})
    request = SimpleNamespace(frame=frame, method="GET", url=page.url+"hop")
    route = SimpleNamespace(request=request, fetch=AsyncMock())
    async with docs.activation(ctrl, {"href": request.url}):
        with pytest.raises(PolicyError, match="owns this tab"):
            await docs.goto(page, request.url)
        pending = asyncio.create_task(docs.read(route))
        await asyncio.wait_for(started.wait(), timeout=1)
        assert ctrl.mutation is None
    release.set()
    with pytest.raises(PolicyError, match="expired"):
        await pending
    route.fetch.assert_not_called()
    page.goto.assert_not_called()
    assert not docs.pending and not docs.active


@pytest.mark.browser
async def test_subresource_redirect_cannot_skip_patterns(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, '<main>Home</main><img src="/denied-image">')
    pages["/denied-image"] = (307, {"Location": "/excluded"}, "")
    await ctrl.goto_document(origin + "/")
    data = await ctrl.page.evaluate("""async () => {
        const plain = await (await fetch('/allowed')).text();
        const inspect = async url => {
            try { return (await fetch(url)).status } catch { return 0 }
        };
        return {plain, redirect: await inspect('/deny'), unowned: await inspect('/hop'),
            direct: await inspect('/excluded')};
    }""")
    assert "Open for collection." in data["plain"]
    assert calls["GET", "/denied-image"] == calls["GET", "/deny"] == calls["GET", "/hop"] == 1
    assert not calls["GET", "/excluded"] and not data["redirect"] and not data["direct"]
    # A fetch cannot be turned into a new top-level visit nor assigned a
    # misleading origin by proxying a redirect body as the initial response.
    assert not data["unowned"] and calls["GET", "/allowed"] == 1
    assert ctrl.page.url == origin + "/"


@pytest.mark.browser
async def test_subresource_keeps_browser_cookies_and_bounded_decoding(redirects, monkeypatch):
    from app.agent import navigation

    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, '<main>Home</main><script src="/app.js"></script>')
    pages["/app.js"] = (200, {"Content-Type": "text/javascript", "Content-Encoding": "gzip"},
                        gzip.compress(b"document.querySelector('main').textContent = 'Ready';"))
    pages["/set"] = (200, {"Set-Cookie": ["app1=one; Path=/", "app2=two; Path=/"]}, "Updated")
    pages["/omitted"] = (200, {"Set-Cookie": "ignored=on; Path=/"}, "Updated")
    pages["/read"] = (200, {}, lambda headers: headers.get("Cookie", "absent"))
    pages["/large"] = (200, {"Content-Encoding": "gzip"}, gzip.compress(b"1"*9000))
    monkeypatch.setattr(navigation, "_RESOURCE_LIMIT", 4096)
    await ctrl.goto_document(origin + "/")
    assert await ctrl.page.inner_text("main") == "Ready"
    data = await ctrl.page.evaluate("""async () => {
        await fetch('/set');
        await fetch('/omitted', {credentials:'omit'});
        const first = await (await fetch('/read')).text();
        const second = await (await fetch('/read',{credentials:'omit'})).text();
        let tooLarge;
        try { tooLarge = (await fetch('/large')).status } catch { tooLarge = 0 }
        return [first,second,tooLarge];
    }""")
    assert set(data[0].split("; ")) == {"app1=one", "app2=two"}
    assert data[1:] == ["absent", 0]
    assert calls["GET", "/read"] == 2 and calls["GET", "/large"] == 1


@pytest.mark.parametrize(("body", "headers"), [
    (b"one", {"Content-Length": "10000"}),
    (b"many" * 5000, {}),
    (gzip.compress(b"small")[:-1], {"Content-Encoding": "gzip"}),
    (gzip.compress(b"none") + b"bad", {"Content-Encoding": "gzip"}),
    (b"one", {"Content-Encoding": "other"}),
])
async def test_resource_wire_and_decoder_bounds(body, headers, monkeypatch):
    from app.agent import navigation

    monkeypatch.setattr(navigation, "_RESOURCE_LIMIT", 1024)
    reply = httpx.Response(200, headers=headers, stream=httpx.ByteStream(body))
    with pytest.raises(PolicyError):
        await navigation._asset_body(reply, "GET")


async def test_no_direct_resource_fallback_if_egress_is_missing():
    owner = Documents(SimpleNamespace(cfg={"navigation_timeout_ms": 500}))
    route = SimpleNamespace(request=SimpleNamespace(method="GET"), continue_=AsyncMock())
    with pytest.raises(PolicyError, match="proxied"):
        await owner.resource(route)
    route.continue_.assert_not_called()
