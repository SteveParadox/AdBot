"""Scope document and resource redirects one hop at a time in the owning tab."""
import asyncio
from base64 import b64encode
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from functools import lru_cache
import secrets
import time
from urllib.parse import urljoin, urlsplit
import zlib

import httpx
from playwright.async_api import Error as BrowserError

from ..security import PolicyError, normalize
from .policy_memory import destination_restricted
from .interaction import VISIBLE_TEXT

_RESOURCE_LIMIT = 8 * 1024 * 1024
_LOCAL_MARKER = "x-adbot-resource"
_HOP_HEADERS = {"connection", "content-length", "keep-alive", "proxy-authenticate", "proxy-authorization",
                "te", "trailer", "transfer-encoding", "upgrade"}


@lru_cache(maxsize=1)
def _tls():
    return httpx.create_ssl_context(trust_env=False)


async def _asset_body(response, method):
    """Bound both wire bytes and expanded bytes, including chunked replies."""
    if method == "HEAD" or response.status_code in {204, 205, 304}:
        return b""
    if int(response.headers.get("content-length", "0")) > _RESOURCE_LIMIT:
        raise PolicyError("Asset exceeds byte limit")
    encoding = response.headers.get("content-encoding", "identity").lower()
    if encoding not in {"identity", "gzip"}:
        raise PolicyError("Unexpected asset encoding")
    decoder = zlib.decompressobj(zlib.MAX_WBITS | 16) if encoding == "gzip" else None
    body, received = bytearray(), 0
    async for block in response.aiter_raw(65536):
        received += len(block)
        if received > _RESOURCE_LIMIT:
            raise PolicyError("Asset exceeds byte limit")
        body.extend(decoder.decompress(block, _RESOURCE_LIMIT - len(body) + 1) if decoder else block)
        if len(body) > _RESOURCE_LIMIT:
            raise PolicyError("Expanded asset exceeds byte limit")
    if decoder and (not decoder.eof or decoder.unused_data or decoder.unconsumed_tail):
        raise PolicyError("Invalid compressed asset")
    return bytes(body)


def redirect_target(current, location):
    if not location or not location.strip() or "\\" in location or any(ord(c) < 32 for c in location):
        raise PolicyError("Missing or unsafe redirect target")
    source = urlsplit(normalize(current))
    target = urlsplit(normalize(urljoin(current, location)))
    if source.scheme == "https" and target.scheme == "http":
        if target.netloc != source.netloc or source.port is not None:
            raise PolicyError("Cross-origin insecure redirect denied")
        # Some canonical links use a clear-text Location on an HTTPS
        # service. Only attempt the independently allowed TLS destination.
        target = target._replace(scheme="https")
    return target.geturl()


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise PolicyError("Redirect deadline reached")
    return max(1, int(seconds * 1000))


@dataclass(frozen=True)
class _Read:
    guard: "_Redirects"
    generation: int
    request_id: str
    network_id: str
    method: str
    url: str
    deadline: float
    seen: tuple[str, ...] = ()

    def check(self):
        if not self.guard.ready or self.guard.generation != self.generation:
            raise PolicyError("The initiating document has changed")
        _remaining(self.deadline)

    def authorize(self, status, locations):
        """Record one possible next read. Only the browser decides to follow."""
        if status not in {301, 302, 303, 307, 308} or len(locations) != 1:
            raise PolicyError("Unsupported or ambiguous redirect")
        location = locations[0]
        if not location.strip() or "\\" in location or any(ord(c) < 32 for c in location):
            raise PolicyError("Invalid resource redirect")
        target = normalize(urljoin(self.url, location))
        if (urlsplit(target)[:2] != urlsplit(self.url)[:2] or target == self.url or target in self.seen
                or len(self.seen) >= 5 or self.request_id in self.guard.next or len(self.guard.next) >= 64):
            raise PolicyError("Resource redirect is outside its permitted chain")
        self.guard.documents.runner.policy.check(target)
        self.check()
        self.guard.next[self.request_id] = replace(self, url=target, seen=(*self.seen, self.url))
        return target


class _Redirects:
    """Bind Chromium's browser-selected GET/HEAD hops to the original tab.

    Playwright exposes the initial route only. A second request interceptor
    receives the browser's actual redirect decisions and current cookies. Its
    one-use local correlation header never goes into the proxy transport.
    """
    def __init__(self, documents, page, session, frame):
        self.documents, self.page, self.session, self.frame = documents, page, session, frame
        self.initial, self.next = {}, {}
        self.generation = 0
        self.ready = True

    def invalidate(self, frame):
        if frame != self.page.main_frame:
            return
        self.generation += 1
        self.initial.clear()
        self.next.clear()

    def close(self, *_):
        self.ready = False
        self.invalidate(self.page.main_frame)
        self.documents.guards.pop(self.page, None)

    @classmethod
    async def attach(cls, documents, page):
        session = await page.context.new_cdp_session(page)
        try:
            frame = (await session.send("Page.getFrameTree"))["frameTree"]["frame"]["id"]
            guard = cls(documents, page, session, frame)
            session.on("Fetch.requestPaused", guard.paused)
            await session.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": "Request"}]})
        except BaseException:
            await session.detach()
            raise
        page.on("close", guard.close)
        page.on("crash", guard.close)
        page.on("framenavigated", guard.invalidate)
        return guard

    def claim(self, marker, request):
        read = self.initial.pop(marker, None)
        if (not read or request.frame != self.page.main_frame or request.method != read.method
                or normalize(request.url) != read.url or not self.ready):
            raise PolicyError("Mismatched browser resource")
        read.check()
        return read

    async def paused(self, event):
        key = event["requestId"]
        try:
            await self._handle(event)
        except Exception:
            try:
                await self.session.send("Fetch.failRequest", {"requestId": key, "errorReason": "BlockedByClient"})
            except BrowserError:
                pass  # Closing or navigating a tab can withdraw an intercepted request.

    async def _handle(self, event):
        key = event["requestId"]
        req = event["request"]
        now = time.monotonic()
        for table in (self.initial, self.next):
            for old in [k for k, item in table.items() if item.deadline <= now]:
                table.pop(old)
        eligible = (self.ready and event.get("networkId") and event.get("frameId") == self.frame
                    and event.get("resourceType") in {"XHR", "Fetch", "Image", "Script", "Stylesheet", "Font"}
                    and req["method"] in {"GET", "HEAD"} and not req.get("hasPostData") and not req.get("postData")
                    and not req.get("postDataEntries")
                    and urlsplit(self.page.url)[:2] == urlsplit(req["url"])[:2])
        if parent := event.get("redirectedRequestId"):
            read = self.next.pop(parent, None)
            if (not read or not eligible or event["networkId"] != read.network_id
                    or req["method"] != read.method or normalize(req["url"]) != read.url):
                raise PolicyError("Unowned or altered resource redirect")
            read.check()
            await self.documents._transfer(req["method"], req["url"], req["headers"],
                                           replace(read, request_id=key), self._deliver)
            return
        options = {"requestId": key}
        if eligible and len(self.initial) < 64:
            marker = secrets.token_hex(16)
            timeout = self.documents.runner.cfg["navigation_timeout_ms"] / 1000
            self.initial[marker] = _Read(self, self.generation, key, event["networkId"], req["method"],
                                         normalize(req["url"]), now + timeout)
            options["headers"] = [{"name": k, "value": v} for k, v in req["headers"].items()
                                  if k.lower() != _LOCAL_MARKER] + [{"name": _LOCAL_MARKER, "value": marker}]
        await self.session.send("Fetch.continueRequest", options)

    async def _deliver(self, read, status, fields, body):
        headers = [{"name": key, "value": line} for key, value in fields.items() for line in value.split("\n")]
        await self.session.send("Fetch.fulfillRequest", {
            "requestId": read.request_id, "responseCode": status, "responseHeaders": headers,
            "body": b64encode(body).decode("ascii"),
        })


@dataclass
class _Activation:
    controller: object
    page: object
    element: dict
    source: str
    claimed: bool = False
    follow: asyncio.Task | None = None
    redirected: bool = False

    def claim(self, request):
        """Bind the first dispatched main-frame read to this one activation."""
        ctrl = self.controller
        if (self.claimed or not ctrl.engine.dispatch_started or request.method != "GET"
                or ctrl.page is not self.page or self.page.url != self.source
                or ctrl.dispatched_write is not None or ctrl.egress_grant is not None
                or ctrl.search_scope and ctrl.search_scope["approved"]):
            return False
        self.claimed = True
        # A GET cannot leave a write opportunity for the landing page.
        ctrl.mutation = None
        if ctrl.search_scope:
            ctrl.search_scope["remaining"] = 0
        actual = normalize(request.url)
        form, link = self.element.get("form"), self.element.get("href")
        if link:
            return actual == normalize(link)
        if form:
            # The browser replaces the action's query with the submitted fields.
            return actual.partition("?")[0] == normalize(form["action"]).partition("?")[0]
        # A scripted button has no known URL. Only trust a first read of
        # the observed origin. Each later hop still needs independent policy.
        return urlsplit(actual)[:2] == urlsplit(normalize(self.source))[:2]


class Documents:
    def __init__(self, runner, memory=None):
        self.runner = runner
        self.memory = memory
        self.pending = {}
        self.active = {}
        self.assets = asyncio.Semaphore(4)
        self.guards = {}
        self._single_hop = None

    async def _document_headers(self, request):
        fields = await request.all_headers()
        # Some engines pause before adding a Cookie header. Only a direct
        # first-party read in this task's non-persistent main frame may use
        # the browser's own URL-scoped state. No private jar in the transport.
        page = request.frame.page
        if ("cookie" not in fields and request.frame == page.main_frame
                and not self.runner.options.get("session_persistence")
                and urlsplit(page.url)[:2] == urlsplit(request.url)[:2]):
            cookies = await page.context.cookies([request.url])
            if cookies and not any(cookie.get("partitionKey") for cookie in cookies):
                fields["cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
        return fields

    async def resource(self, route):
        """Serve one checked GET/HEAD. Reject redirects without a tab guard."""
        request = route.request
        proxy = getattr(self.runner, "proxy", None)
        if not proxy or request.method not in {"GET", "HEAD"} or request.post_data_buffer:
            raise PolicyError("A proxied, read-only asset request is required")
        fields = await request.all_headers()
        marker = fields.pop(_LOCAL_MARKER, None)
        guard = self.guards.get(request.frame.page) if marker else None
        read = guard.claim(marker, request) if guard else None

        async def deliver(_, status, headers, body):
            await route.fulfill(status=status, headers=headers, body=body)

        await self._transfer(request.method, request.url, fields, read, deliver)

    async def _transfer(self, method, address, fields, read, deliver, *, document=None):
        # Static dependencies may live outside document include patterns.
        # The job's explicit exclusions still apply to background requests.
        proxy = getattr(self.runner, "proxy", None)
        if not proxy or method not in {"GET", "HEAD"}:
            raise PolicyError("Only proxied read requests can be continued")
        url = self.runner.policy.check(address, navigation=document is not None)
        # Chromium may deliver a follow-up directly through the redirect
        # owner. Such requests do not pass through Controller.route again.
        if self.memory and destination_restricted(self.memory, url):
            raise PolicyError("Known task restriction blocks browser request")
        if any(fnmatchcase(url, pattern) for pattern in self.runner.cfg.get("excluded_patterns", ())):
            raise PolicyError("Background resource excluded by target patterns")
        timeout = _remaining(read.deadline) if read else self.runner.cfg["navigation_timeout_ms"]
        if getattr(self.runner, "deadline", None) is not None:
            remaining = self.runner.deadline - time.time()
            timeout = min(timeout, _remaining(time.monotonic() + remaining))
        async with asyncio.timeout(timeout / 1000) as allowance, self.assets:
            if read and read.seen:
                await self.runner.permitted(url)
            if read:
                read.check()
            headers = {k.lower(): v for k, v in fields.items()
                       if k.lower() not in _HOP_HEADERS and k.lower() not in {"host", _LOCAL_MARKER}}
            headers["accept-encoding"] = "gzip, identity"
            if document:
                headers.update({"x-adbot-automation": "true", "x-adbot-session": self.runner.id,
                                "user-agent": self.runner.user_agent})
            outgoing = httpx.Request(method, address, headers=headers)
            if str(outgoing.url) != address:
                raise PolicyError("Unexpected resource URL normalization")
            async with httpx.AsyncHTTPTransport(proxy=proxy, retries=0, trust_env=False, verify=_tls()) as transport:
                if getattr(self.runner, "options", {}).get("adaptive"):
                    from .adaptive.read_scope import check_resource

                    until = await document() if document else await check_resource(self.runner, url)
                    allowance.reschedule(min(allowance.when(), asyncio.get_running_loop().time() + until - time.time()))
                    if read:
                        read.check()
                elif document is not None:
                    raise PolicyError("Document policy changed before dispatch")
                response = await transport.handle_async_request(outgoing)
                try:
                    target = None
                    if 300 <= response.status_code < 400 and "location" in response.headers:
                        if not read:
                            raise PolicyError("Unobserved asset redirect")
                        target = read.authorize(response.status_code, response.headers.get_list("location"))
                        body = b""
                    else:
                        body = await _asset_body(response, method)
                    headers = {k: v for k, v in response.headers.items()
                               if k not in _HOP_HEADERS and k != "content-encoding"}
                    if "set-cookie" in headers:
                        headers["set-cookie"] = "\n".join(response.headers.get_list("set-cookie"))
                    if target:
                        # Hand Chromium only the exact authorized origin and path.
                        headers["location"] = target
                    if read:
                        read.check()
                    await deliver(read, response.status_code, headers, body)
                finally:
                    await response.aclose()

    @asynccontextmanager
    async def activation(self, controller, element, enabled=True, *, expected_text=None):
        """A scoped owner for a click, keyboard activation or GET search."""
        if not enabled or element.get("frame") or (element.get("form") or {}).get("method", "GET") != "GET":
            yield
            return
        page = controller.page
        frame = page.main_frame
        if frame in self.active or frame in self.pending:
            raise PolicyError("An active navigation already owns this tab")
        owner = self.active[frame] = _Activation(controller, page, element, page.url)
        try:
            yield
            if owner.follow:
                result = await owner.follow
                if (expected_text and not await page.evaluate(
                    f"text => {VISIBLE_TEXT}.includes(text)", expected_text
                )) or normalize(page.url) != normalize(result.url):
                    raise PolicyError("Expected confirmation missing from the redirected document")
            elif owner.redirected:
                raise PolicyError("The activated redirect could not be verified")
        finally:
            self.active.pop(frame, None)
            if owner.follow:
                owner.follow.cancel()
                await asyncio.gather(owner.follow, return_exceptions=True)

    def source_hop(self, response, source, target):
        """Consume a controlled redirect for the exact committed document."""
        hop, self._single_hop = self._single_hop, None
        if hop and hop[0] is response and hop[1:3] == (source, target):
            return hop[3]

    async def goto(self, page, url, *, wait_until="load", timeout=None):
        self._single_hop = None
        if page.main_frame in self.active:
            raise PolicyError("An active navigation already owns this tab")
        timeout = timeout or self.runner.cfg["navigation_timeout_ms"]
        deadline = time.monotonic() + timeout / 1000
        if getattr(self.runner, "proxy", None) and page not in self.guards:
            try:
                async with asyncio.timeout(timeout / 1000):
                    self.guards[page] = await _Redirects.attach(self, page)
            except BrowserError:
                self.guards[page] = None
                page.on("close", lambda _: self.guards.pop(page, None))
        return await self._navigate(page, url, wait_until, deadline, set())

    async def _navigate(self, page, url, wait_until, deadline, seen):
        frame = page.main_frame
        if frame in self.pending:
            raise PolicyError("An active navigation already owns this tab")
        hop = None
        try:
            while len(seen) < 6:
                current = normalize(url)
                if current in seen:
                    raise PolicyError("Document redirect loop")
                seen.add(current)
                pending = self.pending[frame] = {"source": current, "deadline": deadline}
                try:
                    response = await page.goto(url, wait_until=wait_until, timeout=_remaining(deadline))
                except BrowserError:
                    # A controlled redirect ends this request before the
                    # browser sees a Location. Other errors remain errors.
                    if not pending.get("target"):
                        raise
                else:
                    if not pending.get("target"):
                        if len(seen) > 1 and (not response or response.status in {204, 205}
                                              or normalize(page.url) != current or normalize(response.url) != current):
                            raise PolicyError("Redirect did not commit the permitted document")
                        # Controlled Location reads issue a fresh GET per hop.
                        # Never infer a redirect from two similar URLs or a
                        # change made by client-side history.
                        if (hop and len(seen) == 2 and pending.get("read") and response.status == 200
                                and response.url == current and page.url == current):
                            self._single_hop = (response, *hop)
                        return response
                if len(seen) == 1 and pending.get("read"):
                    hop = (current, pending["target"], pending.get("redirect_status"))
                url = pending["target"]
            raise PolicyError("Document redirect limit exceeded")
        finally:
            self.pending.pop(frame, None)

    async def read(self, route):
        request = route.request
        frame = request.frame
        chain = self.pending.get(frame)
        owner = self.active.get(frame)
        inventory = getattr(self.runner, "options", {}).get("adaptive") is True
        if inventory and not chain:
            raise PolicyError("Inventory inspection requires an explicit document read")
        deadline = time.monotonic() + self.runner.cfg["navigation_timeout_ms"] / 1000
        if chain:
            if chain["source"] != normalize(request.url) or chain.get("claimed"):
                raise PolicyError("Unexpected request during a controlled navigation")
            chain["claimed"] = True
            chain["read"] = request.method == "GET"
            deadline = chain["deadline"]
        elif owner and not owner.claim(request):
            owner = None
        if owner and owner.controller.search_scope:
            deadline = min(deadline, owner.controller.search_scope["until"])
        await self.runner.permitted(request.url)
        if ((chain and self.pending.get(frame) is not chain)
                or (owner and self.active.get(frame) is not owner)):
            raise PolicyError("The navigation owner has expired")
        # Playwright normally routes just the first request of a redirect
        # chain. A final check after page.goto would allow earlier forbidden
        # hops and leave rejected content accessible to the observer.
        if inventory:
            from .adaptive.limits import checked_call
            from .adaptive.read_scope import check_fetch

            if request.method != "GET" or request.post_data_buffer or not self.runner.gate.is_set():
                raise PolicyError("Document read outside permission")

            async def admit():
                if self.pending.get(frame) is not chain or not self.runner.gate.is_set():
                    raise PolicyError("The document owner has expired")
                valid_until = await checked_call(self.runner, check_fetch, self.runner, request.url)
                if (self.pending.get(frame) is not chain or not self.runner.gate.is_set()
                        or time.time() >= valid_until):
                    raise PolicyError("Document read permission expired")
                _remaining(deadline)
                return valid_until

            async def publish(_, status, headers, body):
                if self.pending.get(frame) is not chain or 300 <= status < 400:
                    raise PolicyError("Expired or redirected inventory read")
                await route.fulfill(status=status, headers=headers, body=body)

            # The host uses the browser's current request, without maintaining
            # a separate cookie jar or following redirects. No native fallback.
            async with asyncio.timeout(_remaining(deadline) / 1000):
                fields = await self._document_headers(request)
                await self._transfer(request.method, request.url, fields, None, publish, document=admit)
            return

        response = await route.fetch(max_redirects=0, max_retries=0, timeout=_remaining(deadline))
        try:
            if 300 <= response.status < 400 and "location" in response.headers:
                if owner and not chain:
                    owner.redirected = True
                if not (chain or owner) or response.status not in {301, 302, 303, 307, 308}:
                    raise PolicyError("Unowned browser redirect")
                target = redirect_target(request.url, response.headers["location"])
                target = await self.runner.permitted(target)
                if self.memory and destination_restricted(self.memory, target):
                    raise PolicyError("Known task restriction blocks document redirect")
                _remaining(deadline)
                if chain:
                    if self.pending.get(frame) is not chain:
                        raise PolicyError("Expired document redirect")
                    chain["target"] = target
                    if not any(c in response.headers["location"] for c in "?#"):
                        chain["redirect_status"] = response.status
                # A 204 keeps the current document. Aborting would start an
                # error document navigation racing the authorized next hop.
                await route.fulfill(status=204, headers={"cache-control": "no-store"}, body=b"")
                if not chain and self.active.get(frame) is owner and owner.page.url == owner.source:
                    # Let the existing interaction verifier observe the final
                    # page. The owning action joins or cancels this task.
                    owner.follow = asyncio.create_task(self._navigate(
                        owner.page, target, "domcontentloaded", deadline, {normalize(request.url)},
                    ))
                return
            if ((chain and self.pending.get(frame) is not chain)
                    or (owner and self.active.get(frame) is not owner)):
                raise PolicyError("The navigation owner has expired")
            await route.fulfill(response=response)
        finally:
            await response.dispose()
