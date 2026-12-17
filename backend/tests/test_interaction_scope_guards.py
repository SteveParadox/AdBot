"""Revalidation, scoped site search and confirmation under hostile DOM updates."""
import time

import pytest

from app.agent.search import SUGGESTIONS, SUGGESTION_TARGET
from test_accessibility import decision
from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


@pytest.mark.parametrize("scope", ["shadow", "frame"])
async def test_unbound_key_cannot_edit_through_a_host(lab, scope):  # noqa: F811
    slider = '<input type=range value=3 max=10 aria-label=Level>'
    if scope == "shadow":
        await lab.page.set_content("<div id=host></div>")
        await lab.page.evaluate("v=>document.querySelector('#host').attachShadow({mode:'open'}).innerHTML=v", slider)
        field = lab.page.get_by_role("slider")
    else:
        await lab.page.set_content(f'<iframe srcdoc="{slider}"></iframe>')
        field = lab.page.frame_locator("iframe").get_by_role("slider")
    await field.focus()
    assert await field.input_value() == "3"
    with pytest.raises(ValueError, match="Enable form input|observed focused target"):
        await lab.act(decision("PRESS_KEY", key="ArrowRight"), {"allow_form_input": False})
    assert await field.input_value() == "3"
    assert not lab.engine.dispatch_started


async def test_unbound_key_rechecks_focus_after_any_wait(lab, monkeypatch):  # noqa: F811
    await lab.page.set_content("<button>Help</button><input type=range value=2 max=10>")
    await lab.page.locator("button").focus()
    original = lab.engine.state

    async def redirect(page):
        result = await original(page)
        await page.locator("input").focus()
        return result

    monkeypatch.setattr(lab.engine, "state", redirect)
    with pytest.raises(ValueError, match="changed|Enable form input"):
        await lab.act(decision("PRESS_KEY", key="ArrowRight"), {"allow_form_input": False})
    assert await lab.page.locator("input").input_value() == "2"
    assert not lab.engine.dispatch_started


@pytest.mark.parametrize("attribute", ["aria-controls", "aria-owns"])
async def test_search_suggestions_cannot_borrow_another_fields_options(lab, attribute):  # noqa: F811
    await lab.page.set_content(f"""<section role=search>
      <input type=search {attribute}=first>
      <div role=listbox id=first><div role=option>Mine</div></div>
      <div role=listbox id=second><div role=option>Foreign</div></div>
      </section>""")
    field = lab.page.locator("input")
    assert await field.evaluate(SUGGESTIONS) == [{"label": "Mine", "role": "option"}]
    assert not await field.evaluate(SUGGESTION_TARGET, "Foreign")


@pytest.mark.parametrize("options", [
    '<div role=listbox id=popup><div role=option>Search</div></div><div id=popup></div>',
    '<div role=listbox id=popup style="opacity:0"><div role=option>Search</div></div>',
    '<div id=popup><a href="#unrelated">Search</a></div>',
    '<div role=listbox id=popup><div role=option>Search</div>' + '<div role=option>A</div>' * 30 + '</div>',
])
async def test_unverified_suggestion_ownership_never_selects_an_option(lab, options):  # noqa: F811
    await lab.page.set_content(f"<input type=search aria-controls=popup>{options}")
    assert not await lab.page.locator("input").evaluate(SUGGESTION_TARGET, "Search")


@pytest.mark.parametrize("related", [False, True])
async def test_same_term_in_another_search_menu_cannot_receive_a_click(lab, related):  # noqa: F811
    lab.runner.objective, lab.runner.deadline = "Find public archives", time.time()+30
    field_name = "public archives" if related else "other options"
    other_name = "other options" if related else "public archives"
    obs = await read(lab, f"""<main><section role=search>
        <input aria-label=Find type=search aria-controls=first>
        <div id=first role=listbox>
          <div role=option onclick="document.title='mine'">{field_name}</div></div>
        <div id=second role=listbox>
          <div role=option onclick="document.title='wrong'">{other_name}</div></div>
    </section></main>""")
    field = control(obs, "Find")
    action = decision("SEARCH", text="public archives", target={"element_id": field["element_id"]})
    result = await lab.act(action, {"allow_read_search": True, "allow_form_input": False}, read_only=True)
    assert await lab.page.title() == ("mine" if related else "")
    assert result["interaction"]["search"]["strategy"] == ("exact_suggestion" if related else "suggestions_observed")
    assert lab.search_scope is None and lab.mutation is None


@pytest.mark.parametrize("style", ['style="opacity:0"', 'inert', 'aria-hidden="true"', 'aria-busy="true"'])
async def test_unavailable_confirmation_is_not_success(lab, style):  # noqa: F811
    obs = await read(lab, f"""<button onclick="this.nextElementSibling.textContent='Updated'">Change</button>
      <output {style}>Pending</output>""")
    with pytest.raises(ValueError, match="Expected UI text"):
        await lab.act(choice(control(obs, "Change"), expected_text="Updated"), {})


@pytest.mark.parametrize("message", ["Not accepted", "Unaccepted", "acceptedness"])
async def test_negative_or_partial_confirmation_is_not_success(lab, message):  # noqa: F811
    obs = await read(lab, f"""<button onclick="this.nextElementSibling.textContent='{message}'">Change</button>
      <output>Pending</output>""")
    with pytest.raises(ValueError, match="Expected UI text"):
        await lab.act(choice(control(obs, "Change"), expected_text="accepted"), {})


@pytest.mark.parametrize("css", ["color:transparent", "clip-path:inset(100%)"])
async def test_unpainted_confirmation_never_verifies_a_click(lab, css):  # noqa: F811
    obs = await read(lab, f"""<button onclick="this.nextElementSibling.textContent='Updated'">Change</button>
      <output style="display:block;{css}">Pending</output>""")
    with pytest.raises(ValueError, match="Expected UI text"):
        await lab.act(choice(control(obs, "Change"), expected_text="Updated"), {})


@pytest.mark.parametrize("label", [
    '<span style="color:transparent">Catalog</span>',
    '<span style="display:block;clip-path:inset(100%)">Catalog</span>',
    '<span aria-hidden=true>Catalog</span>',
])
async def test_unpainted_suggestion_is_not_a_visible_search_choice(lab, label):  # noqa: F811
    await lab.page.set_content(f"""<input type=search aria-controls=popup>
      <div role=listbox id=popup><div role=option>{label}</div></div>""")
    field = lab.page.locator("input")
    assert not await field.evaluate(SUGGESTION_TARGET, "Catalog")


async def test_conflicting_form_validation_vetoes_new_confirmation(lab):  # noqa: F811
    obs = await read(lab, """<form onsubmit="event.preventDefault();this.querySelector('input').ariaInvalid='true';
        this.querySelector('output').textContent='Submitted'">
        <input aria-label=Name value=Pat><button>Finish</button><output>Pending</output></form>""")
    with pytest.raises(ValueError, match="validation"):
        await lab.act(choice(control(obs, "Finish"), expected_text="Submitted"), {})
    assert lab.engine.dispatch_started


async def test_shadow_confirmation_is_rendered_and_modal_blocks_background(lab):  # noqa: F811
    await lab.page.set_content("""<main><h1>Background</h1><button>Back</button><p>Unrelated text</p></main>
        <div id=host></div>""")
    await lab.page.evaluate("""() => {
        const root=document.querySelector('#host').attachShadow({mode:'open'});
        root.innerHTML='<dialog><button>Request</button><output>Pending</output></dialog>';
        root.querySelector('button').onclick=()=>root.querySelector('output').textContent='Now ready';
        root.querySelector('dialog').showModal();
    }""")
    obs = await read(lab, directory="table", structure=True, research=True)
    assert obs["observation_metrics"]["blocking_modal"]
    assert not obs.get("directory") and not lab.observer.structural_groups and not obs.get("research_chunks")
    assert "Unrelated" not in obs["text"]
    result = await lab.act(choice(control(obs, "Request"), expected_text="Now ready"), {})
    assert result["interaction"]["verified"] and result["interaction"]["dialogs"]["focus_contained"]


@pytest.mark.parametrize("scope", ["shadow", "frame"])
async def test_scripted_live_search_observes_its_own_results_without_a_second_enter(lab, scope):  # noqa: F811
    lab.runner.objective, lab.runner.deadline = "Find public archives", time.time()+30
    html = """<section role=search><input type=search aria-label=Find
         oninput="this.nextElementSibling.textContent='Published results'"
         onkeydown="if(event.key==='Enter')this.nextElementSibling.textContent='Duplicate submission'">
         <p>None</p></section>"""
    if scope == "shadow":
        await lab.page.set_content("<div id=host></div>")
        await lab.page.evaluate("v=>document.querySelector('#host').attachShadow({mode:'open'}).innerHTML=v", html)
        field = lab.page.locator("p")
    else:
        from html import escape
        await lab.page.set_content(f'<iframe title="Lookup" srcdoc="{escape(html, quote=True)}"></iframe>')
        field = lab.page.frame_locator("iframe").locator("p")
    item = control(await read(lab), "Find")
    action = decision("SEARCH", text="public archives", target={"element_id": item["element_id"]})
    result = await lab.act(action, {"allow_read_search": True, "allow_form_input": False}, read_only=True)
    assert result["interaction"]["search"]["strategy"] == "live_results"
    assert result["interaction"]["verified"]
    assert await field.inner_text() == "Published results"
    assert lab.search_scope is None and lab.mutation is None


async def test_ambiguous_popup_cannot_trigger_implicit_enter_or_button(lab):  # noqa: F811
    lab.runner.objective, lab.runner.deadline = "Find public archives", time.time()+30
    obs = await read(lab, """<section role=search>
       <input type=search aria-label=Find onkeydown="document.title='entered'">
       <button onclick="document.title='clicked'">Search</button>
       <div role=listbox><span role=option>First term</span></div>
       <div role=listbox><span role=option>Second term</span></div></section>""")
    item = control(obs, "Find")
    action = decision("SEARCH", text="public archives", target={"element_id": item["element_id"]})
    result = await lab.act(action, {"allow_read_search": True}, read_only=True)
    assert result["interaction"]["search"]["strategy"] == "ambiguous_suggestions"
    assert not result["interaction"]["verified"] and await lab.page.title() == ""
    assert lab.search_scope is None and lab.mutation is None


async def test_search_popup_retargeted_by_an_input_event_leaves_no_permit(lab):  # noqa: F811
    lab.runner.objective, lab.runner.deadline = "Find public archives", time.time()+30
    obs = await read(lab, """<section role=search>
        <input type=search aria-label=Find aria-controls=one oninput="this.setAttribute('aria-controls','two')">
        <div id=one role=listbox><span role=option>First term</span></div>
        <div id=two role=listbox><span role=option onclick="document.title='wrong'">public archives</span></div>
    </section>""")
    item = control(obs, "Find")
    action = decision("SEARCH", text="public archives", target={"element_id": item["element_id"]})
    with pytest.raises(ValueError, match="changed"):
        await lab.act(action, {"allow_read_search": True}, read_only=True)
    assert await lab.page.title() == ""
    assert lab.search_scope is None and lab.mutation is None


@pytest.mark.parametrize("action", ["CLICK", "PRESS_KEY"])
async def test_role_override_cannot_remove_native_selection_permission(lab, action):  # noqa: F811
    await lab.page.set_content('<input role=button type=range aria-label=Volume value=25 max=100>')
    await lab.page.locator("input").focus()
    item = control(await read(lab), "Volume")
    request = decision(action, target={"element_id": item["element_id"]},
                       **({"key": "ArrowRight"} if action == "PRESS_KEY" else {}))
    with pytest.raises(ValueError, match="Enable form input"):
        await lab.act(request, {"allow_form_input": False})
    assert await lab.page.locator("input").input_value() == "25"
    assert not lab.engine.dispatch_started
