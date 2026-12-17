"""Offline interaction probes. The same assertions and markup run against the pinned base and upgrade."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import async_playwright

from app.agent.contracts import Decision
from app.agent.controller import Controller

pytestmark = pytest.mark.browser


@pytest.fixture
async def lab():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page(viewport={"width": 800, "height": 480})
            runner = SimpleNamespace(cfg={"navigation_timeout_ms": 600}, permitted=AsyncMock(side_effect=lambda url: url))
            yield Controller(runner, page.context, page, {})
        finally:
            await browser.close()


async def read(lab, html=None, **kwargs):
    if html is not None:
        await lab.page.set_content(html)
    return await lab.observer.observe(lab.page, "t1", **kwargs)


def choice(item, **kwargs):
    return Decision(
        observation="Local page", decision="CLICK", reason="Select the observed control", confidence=1,
        expected_result="Change appears", target={"element_id": item["element_id"]}, **kwargs,
    )


def control(observation, name):
    matched = [item for item in observation["elements"] if item["name"] == name]
    assert len(matched) == 1
    return matched[0]


async def test_click_focus_alone_is_unverified(lab):
    obs = await read(lab, "<button>Apply</button>")
    result = await lab.act(choice(control(obs, "Apply")), {})
    assert not result["interaction"]["verified"]


async def test_preexisting_confirmation_cannot_verify_submission(lab):
    obs = await read(lab, "<button>Save</button><output>Saved</output>")
    with pytest.raises(ValueError, match="Expected UI text"):
        await lab.act(choice(control(obs, "Save"), expected_text="Saved"), {})
    assert lab.engine.dispatch_started


async def test_current_confirmation_is_observed(lab):
    obs = await read(lab, """<button onclick="setTimeout(()=>this.nextElementSibling.textContent='Saved',45)">
        Save</button><output>Pending</output>""")
    result = await lab.act(choice(control(obs, "Save"), expected_text="Saved"), {})
    assert result["interaction"]["verified"]


async def test_hidden_panel_cannot_verify_disclosure(lab):
    obs = await read(lab, """<button aria-controls="panel" aria-expanded="false"
        onclick="this.ariaExpanded='true'">Expand</button>
        <div id="panel" style="visibility:hidden">Orders</div>""")
    with pytest.raises(ValueError, match="semantic control"):
        await lab.act(choice(control(obs, "Expand")), {})


async def test_shadow_panel_uses_local_relationship(lab):
    await lab.page.set_content('<div id="panel" hidden>Unrelated</div><div id="host"></div>')
    await lab.page.evaluate("""() => {
        const root = document.querySelector('#host').attachShadow({mode:'open'});
        root.innerHTML = `<button aria-expanded="false" aria-controls="panel">Expand</button>
                          <div id="panel" hidden>Orders</div>`;
        const button = root.querySelector('button');
        button.onclick=()=>{button.ariaExpanded='true'; root.querySelector('#panel').hidden=false};
    }""")
    result = await lab.act(choice(control(await read(lab), "Expand")), {})
    assert result["interaction"]["verified"]
    assert await lab.page.locator("#host #panel").is_visible()


async def test_validation_message_and_submission_gate(lab):
    obs = await read(lab, """<form onsubmit="event.preventDefault();window.sent=true">
        <input aria-label="Code" aria-invalid="true" aria-errormessage="err" value="000">
        <span id="err">Unknown postcode</span><button>Submit</button></form>""")
    field, submit = control(obs, "Code"), control(obs, "Submit")
    with pytest.raises(ValueError, match="validation"):
        await lab.act(choice(submit), {})
    assert field["validation_message"] == "Unknown postcode"
    assert submit["form"]["invalid_count"] == 1
    assert not await lab.page.evaluate("Boolean(window.sent)")


async def test_target_rejects_validation_changes(lab):
    obs = await read(lab, '<form><input aria-label="Code" value="000"><button>Submit</button></form>')
    await lab.page.locator("input").evaluate("e=>e.ariaInvalid='true'")
    with pytest.raises(ValueError, match="changed"):
        await lab.observer.resolve(choice(control(obs, "Submit")), lab.page, "t1")


async def test_control_windows_do_not_report_removals(lab):
    await read(lab, "<button>West</button><button>East</button>")
    lab.observer.request_controls(lab.page, "t1", "West")
    obs = await read(lab)
    assert len(obs["elements"]) == 1
    assert not obs["removed_controls"]
    await lab.page.get_by_text("West").evaluate("e=>e.remove()")
    obs = await read(lab)
    assert [item["name"] for item in obs["removed_controls"]] == ["West"]


async def test_recycled_row_cannot_retarget_same_physical_button(lab):
    obs = await read(lab, """<table><tr aria-rowindex="9">
        <th scope=row>Order Alpha</th><td><button>View</button></td></tr></table>""")
    item = control(obs, "View")
    await lab.page.locator("th").evaluate("e => e.textContent='Order Beta'")
    with pytest.raises(ValueError, match="changed"):
        await lab.observer.resolve(choice(item), lab.page, "t1")


async def test_scoped_query_selects_a_row_header(lab):
    await read(lab, """<table><tr><th scope=row>Order Alpha</th>
      <td><button onclick="document.title='Alpha'">View</button></td></tr>
      <tr><th scope=row>Order Beta</th>
      <td><button onclick="document.title='Beta'">View</button></td></tr></table>""")
    lab.observer.request_controls(lab.page, "t1", "Beta")
    item = control(await read(lab), "View")
    assert item["actionable"] and not item["ambiguous"]
    await lab.act(choice(item), {})
    assert await lab.page.title() == "Beta"


async def test_duplicates_without_distinct_row_headers_stay_ambiguous(lab):
    obs = await read(lab, "<table>" + "<tr><th scope=row>Order</th><td><button>View</button></td></tr>" * 2
                     + "</table>")
    matches = [item for item in obs["elements"] if item["name"] == "View"]
    assert len(matches) == 2 and all(item["ambiguous"] for item in matches)


async def test_modal_background_records_are_unavailable(lab):
    await lab.page.set_content("""<main><table><tr><td>Order one</td></tr><tr><td>Order two</td></tr></table></main>
        <dialog><button>Dismiss</button></dialog>""")
    await lab.page.locator("dialog").evaluate("d=>d.showModal()")
    obs = await read(lab, structure=True)
    assert obs["dialogs"] and not obs.get("record_groups") and not lab.observer.structural_groups
    await lab.page.locator("dialog").evaluate("d=>d.close()")
    assert (await read(lab, structure=True))["record_groups"]


async def test_viewport_tracks_scroll(lab):
    await read(lab, """<main><p>Original heading</p><div style="height:1500px"></div>
        <p style="visibility:hidden">Hidden item</p><p>Current item</p></main>""")
    await lab.page.evaluate("() => scrollTo(0,document.body.scrollHeight)")
    viewport = (await read(lab))["viewport_text"]
    assert "Current item" in viewport and "Original heading" not in viewport and "Hidden item" not in viewport
