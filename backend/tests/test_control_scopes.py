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


@pytest.mark.browser
async def test_nested_frames_open_shadow_and_replacements(control):
    page = control.page
    docs = {
        "https://site.test/": """
            <button>Apply</button>
            <iframe src="/child" title="Catalog"></iframe>
            <iframe src="https://else.test/"></iframe>
            <div id=host></div><script>
            const root = host.attachShadow({mode:'open'});
            root.innerHTML='<button onclick="this.textContent=String(42)">Shadow</button>';
            </script>""",
        "https://site.test/child": '<button>Apply</button><iframe src="https://partner.test/"></iframe>',
        "https://partner.test/": '<button onclick="document.body.dataset.used=1">Apply</button><input type=password value=private>',
        "https://partner.test/next": '<button>Apply</button>',
        "https://else.test/": '<button>Excluded</button>',
    }

    def check(url):
        if url.startswith("https://else.test/"):
            raise ValueError("Outside permitted scope")
        return url

    await page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=docs.get(r.request.url, "")))
    await page.goto("https://site.test/")
    control.observer.frame_policy = SimpleNamespace(check=check)

    async def observe():
        return await control.observer.observe(page, "t1")

    first = await observe()
    assert "Excluded" not in str(first) and "private" not in str(first)
    assert first["observation_metrics"]["blocked_frames"] == 1
    assert first["observation_metrics"]["open_shadow_roots"] == 1
    buttons = [e for e in first["elements"] if e["name"] == "Apply"]
    assert len(buttons) == 3 and len({e["node_token"] for e in buttons}) == 3
    target = next(e for e in buttons if e.get("frame", {}).get("depth") == 2)
    await control.act(choose(target), {})
    frame = page.frame(url="https://partner.test/")
    assert await frame.evaluate("document.body.dataset.used") == "1"
    await frame.goto("https://partner.test/next")
    with pytest.raises(ValueError, match="changed|detached"):
        await control.act(choose(target), {})
    second = await observe()
    new = next(e for e in second["elements"] if e.get("frame", {}).get("depth") == 2)
    assert new["node_token"] != target["node_token"]
    await page.locator("iframe").first.evaluate("e=>e.remove()")
    with pytest.raises(ValueError, match="changed|detached"):
        await control.act(choose(new), {})
    shadow = next(e for e in (await observe())["elements"] if e["name"] == "Shadow")
    await control.act(choose(shadow), {})
    assert await page.locator("#host button").inner_text() == "42"


@pytest.mark.browser
async def test_modal_blocks_descendant_frame_after_observation(control):
    page = control.page
    await page.set_content('<iframe srcdoc="<button>Inside</button>"></iframe><dialog><button>Close</button></dialog>')
    first = await control.observer.observe(page, "t1")
    target = next(e for e in first["elements"] if e["name"] == "Inside")
    await page.locator("dialog").evaluate("e=>e.showModal()")
    with pytest.raises(ValueError, match="changed|modal"):
        await control.act(choose(target), {})
    latest = await control.observer.observe(page, "t1")
    assert not any(e["name"] == "Inside" for e in latest["elements"])


@pytest.mark.browser
async def test_shadow_depth_budget_and_physical_binding(control):
    page = control.page
    await page.set_content("<div id=outer></div><button>Sibling</button>")
    await page.evaluate("""() => {
        let host=document.querySelector('#outer');
        for(let i=1;i<=5;i++) {
            const root=host.attachShadow({mode:'open'});
            root.innerHTML='<button>Depth '+i+'</button><div></div>';
            host=root.querySelector('div');
        }
    }""")
    observation = await control.observer.observe(page, "t1")
    assert observation["observation_metrics"]["truncated"]
    assert observation["observation_metrics"]["open_shadow_roots"] == 4
    assert not any(e["name"] == "Depth 5" for e in observation["elements"])
    deepest = next(e for e in observation["elements"] if e["name"] == "Depth 4")
    assert deepest["shadow_depth"] == 4
    await page.get_by_role("button", name="Depth 4").evaluate("e=>e.replaceWith(e.cloneNode(true))")
    with pytest.raises(ValueError, match="detached|changed"):
        await control.act(choose(deepest), {})


@pytest.mark.browser
async def test_same_url_frame_reload_rebinds_immediately(control):
    page = control.page
    await page.route("https://example.org/**", lambda route: route.fulfill(
        content_type="text/html", body="<button>Continue</button>"))
    control.observer.frame_policy = SimpleNamespace(check=lambda url: url)
    await page.set_content('<iframe src="https://example.org/options"></iframe>')
    first = await control.observer.observe(page, "t1")
    old = first["elements"][0]
    await page.frames[1].goto("https://example.org/options")
    with pytest.raises(ValueError, match="changed|detached"):
        await control.act(choose(old), {})
    fresh = await control.observer.observe(page, "t1")
    assert fresh["observation_metrics"]["blocked_frames"] == 0
    assert fresh["elements"][0]["node_token"] != old["node_token"]


@pytest.mark.browser
async def test_control_query_matches_nearest_section_heading(control):
    await control.page.set_content("""<main><h1>Preferences</h1>
        <section><h2>Invoices</h2><button>Open</button></section>
        <section><h2>Receipts</h2><button>Open</button></section></main>""")
    await control.observer.observe(control.page, "t1")
    await control.act(decision("OBSERVE", control_query="Receipts"), {})
    obs = await control.observer.observe(control.page, "t1")
    assert len(obs["elements"]) == 1
    assert obs["elements"][0]["context"]["heading"] == "Receipts"
    assert obs["elements"][0]["actionable"]


@pytest.mark.browser
async def test_explicit_step_cannot_exceed_keyboard_budget_before_dispatch(control):
    page = control.page
    await page.set_content("""<div role=slider tabindex=0 aria-label=Quantity aria-valuenow=0 data-step=1
        onkeydown="this.ariaValueNow=Number(this.ariaValueNow)+1">Quantity</div>""")
    obs = await control.observer.observe(page, "t1")
    with pytest.raises(ValueError, match="keyboard budget"):
        await control.act(choose(obs["elements"][0], "SET_SLIDER", slider_value=50), {"allow_form_input": True})
    assert not control.engine.dispatch_started
    assert await page.get_by_role("slider").get_attribute("aria-valuenow") == "0"


@pytest.mark.browser
async def test_slider_timeout_preserves_dispatch_uncertainty(control, monkeypatch):
    page = control.page
    await page.set_content('<div role=slider tabindex=0 aria-label="Level" aria-valuenow=0>Level</div>')
    obs = await control.observer.observe(page, "t1")
    original = control.engine.slider_state

    async def timeout_after_press(target):
        if control.engine.dispatch_started:
            raise TimeoutError
        return await original(target)

    monkeypatch.setattr(control.engine, "slider_state", timeout_after_press)
    with pytest.raises(ValueError, match="Slider verification timed out"):
        await control.act(choose(obs["elements"][0], "SET_SLIDER", slider_value=1), {"allow_form_input": True})
    assert control.engine.dispatch_started
