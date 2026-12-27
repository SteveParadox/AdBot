"""Exclusive in-process ownership of mutable browser resources.

Inspired by Browser Use's Agent.run ownership guard; independently implemented
for Playwright runners. Database leases remain the cross-process job authority.
"""

import asyncio
import logging
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from threading import Lock


_lock = Lock()
_active = {}  # id(resource) -> (resource, owner); retain identity until release


@contextmanager
def exclusive_owner(resource, owner, label):
    """Reject overlap, including reentry, without touching the existing owner's state."""
    key = id(resource)
    with _lock:
        if key in _active:
            raise RuntimeError(f"{label} is already in use; each concurrent task requires its own runner and browser")
        _active[key] = (resource, owner)
    try:
        yield
    finally:
        with _lock:
            del _active[key]


@asynccontextmanager
async def document_channel(runner, proxy):
    """With an explicit read budget, native browser sockets have no egress.

    Interception can end before the browser has finished closing. A released
    request must hit a closed channel, even if no route callback runs at all.
    Only the host-side fetcher uses the existing pinned egress proxy.
    """
    if not getattr(runner, "options", {}).get("adaptive"):
        yield proxy
        return

    def deny(reader, writer):
        writer.close()

    async with await asyncio.start_server(deny, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"


@asynccontextmanager
async def managed_driver(manager):
    """Keep ownership if cancellation races Playwright's driver handshake."""
    async with AsyncExitStack() as stack:
        # Playwright starts a child process before __aenter__ returns. Its
        # __aexit__ must be registered even when the caller is cancelled.
        startup = asyncio.create_task(stack.enter_async_context(manager))
        try:
            driver = await asyncio.shield(startup)
        except asyncio.CancelledError:
            # Allow only the local handshake to finish, never browser launch
            # or navigation. Bound shutdown if the driver is unresponsive.
            try:
                await asyncio.wait_for(startup, timeout=3)
            except Exception:
                logging.getLogger(__name__).exception("Driver startup failed during cancellation")
            raise
        yield driver
