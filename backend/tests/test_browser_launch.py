"""Exercise launch options through Runner.run without starting a real browser."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.browser import Runner


@pytest.mark.parametrize("first,second", [
    ({"width": 1920, "height": 1080}, {"width": 1280, "height": 720}),
    ({"width": 1280, "height": 720}, {"width": 1920, "height": 1080}),
])
async def test_chromium_window_dimensions_use_one_preset(monkeypatch, first, second):
    browser = object()
    launch = AsyncMock(return_value=browser)
    choose = Mock(side_effect=[first, second])

    @asynccontextmanager
    async def playwright():
        yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))

    @asynccontextmanager
    async def proxy(*args, **kwargs):
        yield "http://127.0.0.1:1234"

    monkeypatch.setattr("app.browser.async_playwright", playwright)
    monkeypatch.setattr("app.browser.egress_proxy", proxy)
    monkeypatch.setattr("app.browser.polymorph.get_random_viewport", choose)
    monkeypatch.setattr("app.coordination.assign", lambda *args: "fixture-session-identity")
    monkeypatch.setattr("app.outbound.manager", lambda: None)
    runner = object.__new__(Runner)
    runner.id, runner.policy = "window-size-test", object()
    runner.cfg = {"browser": "chromium", "headless": True}
    runner._execute_browser = AsyncMock()

    await runner.run()

    choose.assert_called_once_with()
    launch.assert_awaited_once()
    assert f"--window-size={first['width']},{first['height']}" in launch.await_args.kwargs["args"]
    runner._execute_browser.assert_awaited_once_with(browser)


async def test_cancellation_during_driver_startup_releases_driver_without_browser(monkeypatch):
    started, ready = asyncio.Event(), asyncio.Event()
    launch = AsyncMock()
    closed = []

    @asynccontextmanager
    async def playwright():
        # Playwright starts a subprocess before __aenter__ returns.
        started.set()
        await ready.wait()
        try:
            yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))
        finally:
            closed.append(True)

    @asynccontextmanager
    async def proxy(*args, **kwargs):
        yield "http://127.0.0.1:1234"

    monkeypatch.setattr("app.browser.async_playwright", playwright)
    monkeypatch.setattr("app.browser.egress_proxy", proxy)
    runner = object.__new__(Runner)
    runner.id, runner.policy = "cancel-startup", object()
    runner.cfg = {"browser": "chromium", "headless": True}
    task = asyncio.create_task(runner.run())
    await asyncio.wait_for(started.wait(), 2)
    task.cancel()
    ready.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 3)
    assert closed == [True]
    launch.assert_not_awaited()
