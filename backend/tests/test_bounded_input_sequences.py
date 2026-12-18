"""Every event in a compound input stays within the initial authority."""
import time

import pytest

from app.agent.search import SUGGESTION_TARGET
from test_accessibility import decision
from test_environment_intelligence import control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


async def test_slider_recycled_between_keys_stops_on_first_movement(lab):  # noqa: F811
    obs = await read(lab, """<ul><li><span>Source A</span>
      <div role=slider aria-label=Level tabindex=0 aria-valuemin=0 aria-valuemax=10 aria-valuenow=1
       onkeydown="this.ariaValueNow=Number(this.ariaValueNow)+1;this.previousElementSibling.textContent='Source B'">
       Setting</div></li></ul>""")
    item = control(obs, "Level")
    action = decision("SET_SLIDER", slider_value=4, target={"element_id": item["element_id"]})
    with pytest.raises(ValueError, match="Slider changed"):
        await lab.act(action, {"allow_form_input": True})
    assert await lab.page.get_by_role("slider").get_attribute("aria-valuenow") == "2"
    assert lab.engine.dispatch_started


async def test_unbound_edit_rechecks_record_identity_before_dispatch(lab, monkeypatch):  # noqa: F811
    await lab.page.set_content('<ul><li><span>First</span><input type=range value=3 max=10></li></ul>')
    await lab.page.locator("input").focus()
    original = lab.engine.state

    async def reuse(page):
        result = await original(page)
        await page.locator("span").evaluate("e=>e.textContent='Second'")
        return result

    monkeypatch.setattr(lab.engine, "state", reuse)
    with pytest.raises(ValueError, match="changed"):
        await lab.act(decision("PRESS_KEY", key="ArrowRight"), {"allow_form_input": True})
    assert await lab.page.locator("input").input_value() == "3"
    assert not lab.engine.dispatch_started


@pytest.mark.parametrize("event", ["clear", "move"])
async def test_keyboard_typing_stops_on_permission_or_focus_change(lab, event):  # noqa: F811
    handler = ("if(!this.value)this.type='password'" if event == "clear"
               else "if(this.value==='x')this.nextElementSibling.focus()")
    obs = await read(lab, f"""<input aria-label=First value=previous oninput="{handler}">
                             <input aria-label=Other>""")
    item = control(obs, "First")
    action = decision("TYPE", text="xyz", input_method="keyboard", target={"element_id": item["element_id"]})
    with pytest.raises(ValueError):
        await lab.act(action, {"allow_form_input": True})
    assert await lab.page.locator("input").last.input_value() == ""
    assert await lab.page.locator("input").first.input_value() == ("" if event == "clear" else "x")
    assert lab.engine.dispatch_started


async def test_suggestion_with_conflicting_action_label_never_receives_a_click(lab):  # noqa: F811
    lab.runner.objective, lab.runner.deadline = "Find public archives", time.time()+30
    obs = await read(lab, """<section role=search>
        <input type=search aria-label=Find aria-controls=one>
        <div id=one role=listbox>
        <span role=option aria-labelledby=action onclick="document.title='wrong'">public archives</span>
        </div><span id=action>Other action</span>
    </section>""")
    assert not await lab.page.locator("input").evaluate(SUGGESTION_TARGET, "public archives")
    item = control(obs, "Find")
    query = decision("SEARCH", text="public archives", target={"element_id": item["element_id"]})
    result = await lab.act(query, {"allow_read_search": True}, read_only=True)
    assert await lab.page.title() == "" and not result["interaction"]["verified"]
    assert lab.search_scope is None and lab.mutation is None


async def test_stable_keyboard_input_still_delivers_real_key_events(lab):  # noqa: F811
    obs = await read(lab, """<input aria-label=Subject onkeyup="this.nextElementSibling.textContent='Key: '+event.key">
       <output>Ready</output>""")
    item = control(obs, "Subject")
    action = decision("TYPE", text="Ocean", input_method="keyboard", target={"element_id": item["element_id"]},
                      expected_text="Key: n")
    result = await lab.act(action, {"allow_form_input": True})
    assert result["interaction"]["verified"] and await lab.page.locator("input").input_value() == "Ocean"
