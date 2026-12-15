from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import async_playwright
from pydantic import ValidationError

from app.agent.controller import Controller
from test_accessibility import decision


@pytest.fixture
async def control():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page()
            runner = SimpleNamespace(cfg={"navigation_timeout_ms": 1200}, objective="Review settings",
                                     permitted=AsyncMock(side_effect=lambda url: url))
            yield Controller(runner, page.context, page, {})
        finally:
            await browser.close()


def choose(element, action="CLICK", **kwargs):
    return decision(action, target={"element_id": element["element_id"]}, **kwargs)


def test_slider_contract():
    for value in ("3", True, None, float("inf")):
        with pytest.raises(ValidationError):
            decision("SET_SLIDER", target={"element_id": "e1"}, slider_value=value)
    with pytest.raises(ValidationError):
        decision("SET_SLIDER", slider_value=3)


@pytest.mark.browser
async def test_verified_sliders(control):
    page = control.page
    await page.set_content("""
        <input aria-label="Volume" type=range min=1 max=11 step=0.5 value=2>
        <div role=slider tabindex=0 aria-label="Size" aria-valuenow=4 aria-valuemin=0 aria-valuemax=8
            onkeydown="this.ariaValueNow=Number(this.ariaValueNow)+(event.key==='ArrowUp'?1:-1)">Size</div>
        <div role=slider tabindex=0 aria-label="Frozen" aria-valuenow=4>Fixed</div>
        <input aria-label="Readonly" type=range readonly value=2>
    """)

    async def slider(name, value):
        obs = await control.observer.observe(page, "t1")
        row = next(e for e in obs["elements"] if e["name"] == name)
        if name == "Volume":
            assert row["slider"]["step"] == "0.5"
        return choose(row, "SET_SLIDER", slider_value=value)

    options = {"allow_form_input": True}
    with pytest.raises(ValueError, match="Enable form"):
        await control.act(await slider("Volume", 4), {"allow_form_input": False})
    for val in (14, 2.25):
        with pytest.raises(ValueError, match="range|step"):
            await control.act(await slider("Volume", val), options)
    with pytest.raises(ValueError, match="Read-only"):
        await control.act(await slider("Readonly", 5), options)
    stale = await slider("Volume", 4)
    await page.locator("input").first.evaluate("e=>e.replaceWith(e.cloneNode(true))")
    with pytest.raises(ValueError, match="changed|replaced|detached"):
        await control.act(stale, options)
    for name, val in (("Volume", 4.5), ("Size", 6), ("Size", 3), ("Size", 3)):
        outcome = await control.act(await slider(name, val), options)
        assert outcome["interaction"]["verified"]
    assert await page.locator("input").first.input_value() == "4.5"
    assert await page.get_by_role("slider", name="Size").get_attribute("aria-valuenow") == "3"
    with pytest.raises(ValueError, match="did not move"):
        await control.act(await slider("Frozen", 6), options)
    assert control.engine.dispatch_started


@pytest.mark.browser
async def test_control_query_scoped_windows_and_navigation(control):
    page = control.page
    await page.set_content("<main>" + "".join(f"<button>Button {i}</button>" for i in range(87))
                           + '<input type=password value="not-public"><section aria-label="Packing">'
                           + "".join(f"<button>Box {i}</button>" for i in range(30)) + "</section></main>")
    observer = control.observer
    first = await observer.observe(page, "t1")
    assert len(first["elements"]) == 80 and first["observation_metrics"]["truncated"]
    assert not any(e["name"].startswith("Box") for e in first["elements"])
    seen = set()
    for count in (12, 12, 6, 0):
        await control.act(decision("OBSERVE", control_query="Packing"), {})
        more = await observer.observe(page, "t1")
        ids = {e["node_token"] for e in more["elements"]}
        metrics = more["observation_metrics"]
        print("window", len(ids), metrics["duration_ms"], metrics["characters"])
        assert len(ids) == count and ids.isdisjoint(seen)
        assert metrics["characters"] < 45000 and "not-public" not in str(more)
        seen |= ids
        assert metrics["matching_remaining"] == 30 - len(seen)
    await control.act(decision("OBSERVE", control_query="Packing"), {})
    await page.goto("data:text/html,<button>Continue</button>")
    result = await observer.observe(page, "t1")
    assert result["observation_metrics"]["expansion"] == "document_changed"
    assert result["elements"][0]["name"] == "Continue"


@pytest.mark.browser
async def test_expansion_preserves_ambiguity_and_stale_rejection(control):
    page = control.page
    await page.set_content('<section aria-label="Support"><button>Apply</button></section>' * 2)
    await control.observer.observe(page, "t1")
    await control.act(decision("OBSERVE", control_query="Support"), {})
    result = await control.observer.observe(page, "t1")
    assert len(result["elements"]) == 2
    assert all(e["ambiguous"] for e in result["elements"])
    with pytest.raises(ValueError, match="Ambiguous"):
        await control.act(choose(result["elements"][0]), {})
