"""Scope and follow document redirects one hop at a time in the owning tab."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import lru_cache
import time
from urllib.parse import urljoin, urlsplit
import zlib

import httpx
from playwright.async_api import Error as BrowserError

from ..security import PolicyError, normalize
from .interaction import VISIBLE_TEXT

_RESOURCE_LIMIT = 8 * 1024 * 1024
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
    def __init__(self, runner):
        self.runner = runner
        self.pending = {}
        self.active = {}
        self.assets = asyncio.Semaphore(4)

    async def resource(self, route):
        """Deliver one checked GET/HEAD without a browser-managed redirect.

        Sending a redirected response body at the original URL can change
        its origin. Reject that case. Use the pinned transport once, without
        a client cookie jar, a second send, or an unbounded route.fetch().
        """
        request = route.request
        proxy = getattr(self.runner, "proxy", None)
        if not proxy or request.method not in {"GET", "HEAD"} or request.post_data_buffer:
            raise PolicyError("A proxied, read-only asset request is required")
        # Static dependencies may live outside document include patterns.
        # The job's explicit exclusions still apply to background requests.
        url = normalize(request.url)
        if any(fnmatchcase(url, pattern) for pattern in self.runner.cfg.get("excluded_patterns", ())):
            raise PolicyError("Background resource excluded by target patterns")
        async with asyncio.timeout(self.runner.cfg["navigation_timeout_ms"] / 1000), self.assets:
            fields = await request.all_headers()
            headers = {k: v for k, v in fields.items() if k not in _HOP_HEADERS and k != "host"}
            headers["accept-encoding"] = "gzip, identity"
            outgoing = httpx.Request(request.method, request.url, headers=headers)
            if str(outgoing.url) != request.url:
                raise PolicyError("Unexpected resource URL normalization")
            async with httpx.AsyncHTTPTransport(proxy=proxy, retries=0, trust_env=False, verify=_tls()) as transport:
                response = await transport.handle_async_request(outgoing)
                try:
                    if 300 <= response.status_code < 400 and "location" in response.headers:
                        raise PolicyError("Redirecting background resources are unavailable")
                    body = await _asset_body(response, request.method)
                    headers = {k: v for k, v in response.headers.items()
                               if k not in _HOP_HEADERS and k != "content-encoding"}
                    if "set-cookie" in headers:
                        headers["set-cookie"] = "\n".join(response.headers.get_list("set-cookie"))
                    await route.fulfill(status=response.status_code, headers=headers, body=body)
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

    async def goto(self, page, url, *, wait_until="load", timeout=None):
        if page.main_frame in self.active:
            raise PolicyError("An active navigation already owns this tab")
        timeout = timeout or self.runner.cfg["navigation_timeout_ms"]
        return await self._navigate(page, url, wait_until, time.monotonic() + timeout / 1000, set())

    async def _navigate(self, page, url, wait_until, deadline, seen):
        frame = page.main_frame
        if frame in self.pending:
            raise PolicyError("An active navigation already owns this tab")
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
                        return response
                url = pending["target"]
            raise PolicyError("Document redirect limit exceeded")
        finally:
            self.pending.pop(frame, None)

    async def read(self, route):
        request = route.request
        frame = request.frame
        chain = self.pending.get(frame)
        owner = self.active.get(frame)
        deadline = time.monotonic() + self.runner.cfg["navigation_timeout_ms"] / 1000
        if chain:
            if chain["source"] != normalize(request.url) or chain.get("claimed"):
                raise PolicyError("Unexpected request during a controlled navigation")
            chain["claimed"] = True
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
        response = await route.fetch(max_redirects=0, max_retries=0, timeout=_remaining(deadline))
        try:
            if 300 <= response.status < 400 and "location" in response.headers:
                if owner and not chain:
                    owner.redirected = True
                if not (chain or owner) or response.status not in {301, 302, 303, 307, 308}:
                    raise PolicyError("Unowned browser redirect")
                target = redirect_target(request.url, response.headers["location"])
                target = await self.runner.permitted(target)
                _remaining(deadline)
                if chain:
                    if self.pending.get(frame) is not chain:
                        raise PolicyError("Expired document redirect")
                    chain["target"] = target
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
