"""Composition of controls, embedded documents and implicit submission."""
import pytest

from app.agent.memory import semantic_action_key
from app.agent.progress import action_signature
from test_accessibility import decision
from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


async def test_shadow_control_inherits_outer_record_without_borrowing_label_ids(lab):  # noqa: F811
    await lab.page.set_content("""<ul><li><span>North</span><div></div></li>
       <li><span>South</span><div></div></li></ul>""")
    await lab.page.evaluate("""() => {
      for(const host of document.querySelectorAll('li > div')){
        const root=host.attachShadow({mode:'open'});
        root.innerHTML='<button>Inspect</button>';
        root.querySelector('button').onclick=()=>document.title=host.previousElementSibling.textContent;
      }
    }""")
    original = await read(lab)
    buttons = [item for item in original["elements"] if item["role"] == "button"]
    assert len(buttons) == 2 and all(item["actionable"] for item in buttons)
    lab.observer.request_controls(lab.page, "t1", "South")
    selected = control(await read(lab), "Inspect")
    await lab.act(choice(selected), {})
    assert await lab.page.title() == "South"


async def test_frame_hosts_in_recycled_records_retain_distinct_action_history(lab):  # noqa: F811
    obs = await read(lab, """<ul><li><span>July</span><iframe title=Results srcdoc="<button>Read</button>"></iframe></li>
       <li><span>August</span><iframe title=Results srcdoc="<button>Read</button>"></iframe></li></ul>""")
    actions = [choice(item) for item in obs["elements"] if item["role"] == "button"]
    assert len(actions) == 2
    a, b = actions
    assert action_signature(a, obs) != action_signature(b, obs)
    assert semantic_action_key(a.model_dump(), obs) != semantic_action_key(b.model_dump(), obs)
    await lab.page.locator("span").first.evaluate("e=>e.textContent='September'")
    with pytest.raises(ValueError, match="Frame changed"):
        await lab.act(a, {})
    assert not lab.engine.dispatch_started


async def test_implicit_submitter_override_requires_an_observed_choice(lab):  # noqa: F811
    await lab.page.set_content("""<form onsubmit="event.preventDefault();document.title='submitted'">
       <input aria-label=Term><button formmethod=post formaction=/submit>Record</button></form>""")
    await lab.page.locator("input").focus()
    field = control(await read(lab), "Term")
    action = decision("PRESS_KEY", key="Enter", target={"element_id": field["element_id"]})
    with pytest.raises(ValueError, match="submitter"):
        await lab.act(action, {"allow_form_input": True})
    assert not lab.engine.dispatch_started and await lab.page.title() == ""


async def test_stable_submitter_allows_explicit_keyboard_entry(lab):  # noqa: F811
    await lab.page.set_content("""<form onsubmit="event.preventDefault();this.querySelector('output').textContent='Entered'">
       <input aria-label=Term><button>Record</button><output>Ready</output></form>""")
    await lab.page.locator("input").focus()
    field = control(await read(lab), "Term")
    action = decision("PRESS_KEY", key="Enter", target={"element_id": field["element_id"]}, expected_text="Entered")
    result = await lab.act(action, {"allow_form_input": True})
    assert result["interaction"]["verified"]


async def test_validation_in_original_form_vetoes_a_removed_submitter(lab):  # noqa: F811
    obs = await read(lab, """<form onsubmit="event.preventDefault();this.querySelector('input').ariaInvalid='true';
         this.querySelector('button').remove();this.querySelector('output').textContent='Sent'">
       <input aria-label=Text><button>Finish</button><output>Ready</output></form>""")
    with pytest.raises(ValueError, match="validation"):
        await lab.act(choice(control(obs, "Finish"), expected_text="Sent"), {})
    assert lab.engine.dispatch_started


async def test_frame_document_root_changed_around_a_preserved_control(lab):  # noqa: F811
    obs = await read(lab, '<iframe srcdoc="<button>Confirm</button>"></iframe>')
    old = control(obs, "Confirm")
    await lab.page.locator("iframe").evaluate("""host=>{
       const doc=host.contentDocument, root=doc.createElement('html');
       root.appendChild(doc.body);
       doc.documentElement.replaceWith(root);
    }""")
    with pytest.raises(ValueError, match="Frame changed"):
        await lab.act(choice(old), {})
    fresh = control(await read(lab), "Confirm")
    assert fresh["node_token"] != old["node_token"]
    assert not lab.engine.dispatch_started
