"""Scope and follow document redirects one hop at a time in the owning tab."""
import time
from urllib.parse import urljoin, urlsplit

from playwright.async_api import Error as BrowserError

from ..security import PolicyError, normalize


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


class Documents:
    def __init__(self, runner):
        self.runner = runner
        self.pending = {}

    async def goto(self, page, url, *, wait_until="load", timeout=None):
        frame = page.main_frame
        if frame in self.pending:
            raise PolicyError("An active navigation already owns this tab")
        timeout = timeout or self.runner.cfg["navigation_timeout_ms"]
        deadline = time.monotonic() + timeout / 1000
        seen = set()
        try:
            for _ in range(6):
                current = normalize(url)
                if current in seen:
                    raise PolicyError("Document redirect loop")
                seen.add(current)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PolicyError("Redirect deadline reached")
                pending = self.pending[frame] = {"source": current}
                try:
                    response = await page.goto(url, wait_until=wait_until, timeout=max(1, int(remaining * 1000)))
                except BrowserError:
                    # A controlled redirect ends this request before the
                    # browser sees a Location. Other errors remain errors.
                    if not pending.get("target"):
                        raise
                else:
                    if not pending.get("target"):
                        return response
                url = pending["target"]
            raise PolicyError("Document redirect limit exceeded")
        finally:
            self.pending.pop(frame, None)

    async def read(self, route):
        request = route.request
        await self.runner.permitted(request.url)
        # Playwright normally routes just the first request of a redirect
        # chain. A final check after page.goto would allow earlier forbidden
        # hops and leave rejected content accessible to the observer.
        response = await route.fetch(max_redirects=0, max_retries=0,
                                     timeout=self.runner.cfg["navigation_timeout_ms"])
        try:
            if 300 <= response.status < 400 and response.headers.get("location"):
                chain = self.pending.get(request.frame)
                if (not chain or chain["source"] != normalize(request.url) or "target" in chain
                        or response.status not in {301, 302, 303, 307, 308}):
                    raise PolicyError("Unowned browser redirect")
                target = redirect_target(request.url, response.headers["location"])
                chain["target"] = await self.runner.permitted(target)
                # A 204 keeps the current document. Aborting would start an
                # error document navigation racing the authorized next hop.
                await route.fulfill(status=204, headers={"cache-control": "no-store"}, body=b"")
                return
            await route.fulfill(response=response)
        finally:
            await response.dispose()
