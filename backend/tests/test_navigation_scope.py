"""Synthetic loopback redirects through the job's real egress proxy."""

import asyncio
from collections import Counter
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import AsyncMock

import httpx
from playwright.async_api import Error as BrowserError, async_playwright
import pytest

from app.agent.contracts import Decision
from app.agent.controller import Controller
from app.agent.navigation import Documents, _Read, _Redirects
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
            if "x-adbot-resource" in self.headers:
                calls["META", "marker"] += 1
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

        do_HEAD = do_POST = do_GET = dispatch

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
async def test_subresource_redirect_cannot_skip_patterns(redirects, monkeypatch):
    ctrl, origin, pages, calls = redirects
    # A browser without per-hop interception still blocks every redirect.
    monkeypatch.setattr(ctrl.context, "new_cdp_session", AsyncMock(side_effect=BrowserError("unsupported")))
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
async def test_owned_resource_hops_keep_native_redirect_modes_and_credentials(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/hop"] = (302, {"Location": "next", "Set-Cookie": "stage=first; Path=/; HttpOnly"}, "")
    pages["/next"] = (307, {"Location": "/end", "Set-Cookie": "stage=second; Path=/; HttpOnly"}, "")
    pages["/end"] = (200, {}, lambda headers: headers.get("Cookie", "none"))
    await ctrl.goto_document(origin + "/")

    async def attempt(mode, credentials="include", method="GET"):
        return await ctrl.page.evaluate("""async ([redirect, credentials, method]) => {
            try {
                const r = await fetch('/hop', {redirect,credentials,method});
                return [r.status,r.type,r.redirected,r.url.replace(location.origin,''),await r.text()];
            } catch { return 'blocked' }
        }""", [mode, credentials, method])

    assert await attempt("manual") == [0, "opaqueredirect", False, "/hop", ""]
    assert await attempt("error") == "blocked"
    assert not calls["GET", "/next"] and not calls["GET", "/end"]
    await ctrl.context.clear_cookies()
    assert await attempt("follow", "omit") == [200, "basic", True, "/end", "none"]
    assert not await ctrl.context.cookies()
    assert await attempt("follow") == [200, "basic", True, "/end", "stage=second"]
    assert await attempt("follow", method="HEAD") == [200, "basic", True, "/end", ""]
    assert calls["GET", "/hop"] == 4
    assert calls["GET", "/next"] == calls["GET", "/end"] == 2
    assert all(calls["HEAD", path] == 1 for path in ["/hop", "/next", "/end"])
    assert not calls["META", "marker"] and ctrl.page.url == origin + "/"


@pytest.mark.browser
async def test_redirected_stylesheet_resolves_relative_dependencies_at_its_final_url(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, """
        <link rel="stylesheet" href="/style">
        <main>Ready</main><script src="/app"></script>""")
    pages["/style"] = (302, {"Location": "/static/paint.css"}, "")
    pages["/app"] = (308, {"Location": "/static/check.js"}, "")
    pages["/static/paint.css"] = (200, {"Content-Type": "text/css"},
                                  "main{color:rgb(1,2,3);background-image:url('mark.svg')}")
    pages["/static/mark.svg"] = (200, {"Content-Type": "image/svg+xml"}, '<svg xmlns="http://www.w3.org/2000/svg"/>')
    pages["/static/check.js"] = (200, {"Content-Type": "text/javascript"},
                                 "document.querySelector('main').textContent='Updated'")
    await ctrl.goto_document(origin + "/")
    assert await ctrl.page.inner_text("main") == "Updated"
    assert await ctrl.page.locator("main").evaluate("e=>getComputedStyle(e).color") == "rgb(1, 2, 3)"
    assert calls["GET", "/static/mark.svg"] == 1 and not calls["GET", "/mark.svg"]
    assert not calls["META", "marker"] and ctrl.page.url == origin + "/"


@pytest.mark.browser
async def test_owned_resources_stop_before_repetition_exclusion_and_exhaustion(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, '<main>Start</main><img src="/hop">')
    pages["/hop"] = (301, {"Location": "/deny"}, "")
    pages["/again"] = (302, {"Location": "/again"}, "")
    pages["/bounce"] = (302, {"Location": "/spiral"}, "")
    pages["/spiral"] = (308, {"Location": "/bounce"}, "")
    for i in range(10):
        pages[f"/long/{i}"] = (302, {"Location": f"/long/{i+1}"}, "")
    await ctrl.goto_document(origin + "/")
    assert calls["GET", "/hop"] == calls["GET", "/deny"] == 1
    for path in ("/hop", "/again", "/bounce", "/long/0"):
        outcome = await ctrl.page.evaluate("""async path => {
            try { return (await fetch(path)).status } catch {return 0}
        }""", path)
        assert outcome == 0
    assert not calls["GET", "/excluded"] and calls["GET", "/deny"] == 2
    assert calls["GET", "/again"] == calls["GET", "/bounce"] == calls["GET", "/spiral"] == 1
    assert sum(count for (_, path), count in calls.items() if path.startswith("/long/")) == 6
    assert not calls["META", "marker"] and ctrl.page.url == origin + "/"


@pytest.mark.browser
async def test_parallel_identical_resources_have_independent_cookie_and_hop_scopes(redirects):
    ctrl, origin, pages, calls = redirects
    pages["/hop"] = (302, {"Location": "/finish"}, "")
    pages["/finish"] = (200, {}, lambda headers: headers.get("Cookie", "none"))
    await ctrl.goto_document(origin + "/")
    results = await ctrl.page.evaluate("""async () => {
        document.cookie='local=visible; Path=/';
        return Promise.all(Array.from({length:6},async (_,i) => {
            const r = await fetch('/hop',{cache:'no-store',credentials:i%2?'omit':'include'});
            return [r.redirected,r.url.replace(location.origin,''),await r.text()];
        }))
    }""")
    assert results == [[True, "/finish", "none" if i%2 else "local=visible"] for i in range(6)]
    assert calls["GET", "/hop"] == calls["GET", "/finish"] == 6
    assert not calls["META", "marker"]
    guard = ctrl.documents.guards[ctrl.page]
    assert not guard.next and not guard.initial
    await ctrl.page.close()
    assert not ctrl.documents.guards and not guard.ready


def resource_scope():
    docs = Documents(SimpleNamespace(policy=Policy(["first.invalid", "second.invalid"])))
    page = SimpleNamespace(main_frame=object(), url="https://first.invalid/view")
    session = SimpleNamespace(send=AsyncMock())
    guard = _Redirects(docs, page, session, "main")
    docs._transfer = AsyncMock()
    prior = _Read(guard, 0, "first", "network", "GET", "https://first.invalid/start", time.monotonic()+5)
    return guard, prior


@pytest.mark.parametrize("targets", [
    ["http://first.invalid/finish"], ["https://second.invalid/finish"], ["//second.invalid/finish"],
    ["https://first.invalid:444/finish"], ["/finish", "/other"], [""], ["/start"], ["data:,value"],
    ["/finish\nLocation: /other"], ["/\\other"], ["https://user@first.invalid/finish"],
])
def test_resource_redirect_requires_one_unchanged_secure_origin(targets):
    guard, read = resource_scope()
    with pytest.raises(PolicyError):
        read.authorize(302, targets)
    assert not guard.next


@pytest.mark.parametrize("alteration", ["url", "networkId", "frameId", "method", "postData", "expired", "navigated"])
async def test_resource_handoffs_are_bound_and_consumed(alteration):
    guard, read = resource_scope()
    target = read.authorize(307, ["/finish"])
    event = {"requestId": "second", "redirectedRequestId": "first", "networkId": "network",
             "frameId": "main", "resourceType": "XHR", "request": {"url": target, "method": "GET", "headers": {}}}
    if alteration in {"url", "method", "postData"}:
        event["request"][alteration] = {"url": target+"?changed", "method":"POST", "postData": "wire"}[alteration]
    elif alteration == "expired":
        from dataclasses import replace
        guard.next["first"] = replace(guard.next["first"], deadline=0)
    elif alteration == "navigated":
        guard.invalidate(guard.page.main_frame)
    else:
        event[alteration] = "other"
    await guard.paused(event)
    guard.session.send.assert_awaited_once_with(
        "Fetch.failRequest", {"requestId": "second", "errorReason": "BlockedByClient"}
    )
    guard.documents._transfer.assert_not_called()
    assert not guard.next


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


@pytest.mark.browser
async def test_observed_query_is_withheld_on_redirected_and_scripted_reads(redirects):
    from app.agent.policy_memory import restrict_search_destinations

    ctrl, origin, pages, calls = redirects
    pages["/"] = (200, {}, '<form action="/offers" role="search"><input name="region"></form>')
    pages["/offers"] = (200, {}, "Offers")
    pages["/nearby"] = (302, {"Location": "/offers?region=west"}, "")
    await ctrl.goto_document(origin + "/")
    observation = await ctrl.observer.observe(ctrl.page, "t1")
    spec = {"objective": "Read public listings.", "success_criteria": ["Never send any search queries."]}
    restrict_search_destinations(ctrl.memory, spec, observation)
    result = await ctrl.page.evaluate("""async () => {
        const inspect = async url => {
            try { return (await fetch(url)).status } catch { return 0 }
        };
        return [await inspect('/offers?region=east'), await inspect('/nearby')];
    }""")
    assert result == [0, 0] and not calls["GET", "/offers"]
    await ctrl.goto_document(origin + "/offers?page=2")
    assert calls["GET", "/offers"] == 1
    with pytest.raises((BrowserError, PolicyError)):
        await ctrl.goto_document(origin + "/nearby")
    assert calls["GET", "/offers"] == 1 and calls["GET", "/nearby"] == 2
