"""Browser failures must remain distinguishable from a stale control."""

from playwright.async_api import Error as BrowserError, Locator, TimeoutError as BrowserTimeout
import pytest

from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


async def test_native_timeout_reaches_controller_recovery(lab, monkeypatch):  # noqa: F811
    item = control(await read(lab, "<button>View</button>"), "View")
    failure = BrowserTimeout("Timeout during native read")

    async def timeout(*args, **kwargs):
        raise failure

    monkeypatch.setattr(Locator, "aria_snapshot", timeout)
    with pytest.raises(BrowserTimeout) as caught:
        await lab.observer.resolve(choice(item), lab.page, "t1")
    assert caught.value is failure
    assert not lab.engine.dispatch_started


async def test_closed_target_preserves_browser_failure(lab):  # noqa: F811
    item = control(await read(lab, "<button>View</button>"), "View")
    await lab.page.close()
    with pytest.raises(BrowserError):
        await lab.observer.resolve(choice(item), lab.page, "t1")
    assert not lab.engine.dispatch_started


async def test_closed_page_during_second_read_is_not_a_changed_target(lab, monkeypatch):  # noqa: F811
    locate = lab.observer.locate
    attempts = 0

    async def change_then_close(*args):
        nonlocal attempts
        result = await locate(*args)
        attempts += 1
        if attempts == 1:
            await lab.page.locator("button").evaluate("b=>b.setAttribute('aria-pressed','true')")
        else:
            await lab.page.close()
        return result

    monkeypatch.setattr(lab.observer, "locate", change_then_close)
    with pytest.raises(BrowserError):
        await read(lab, "<button>View</button>")
    assert attempts == 2 and not lab.observer.registry
