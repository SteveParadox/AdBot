"""Additional challenge cases for observation, activation and confirmation."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.memory import semantic_action_key
from app.agent.progress import action_signature
from app.agent.search import SUGGESTIONS, SUGGESTION_TARGET
from test_browser import fixture_server  # noqa: F401
from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = pytest.mark.browser


async def test_trial_cannot_retarget_virtual_control(lab, monkeypatch):  # noqa: F811
    obs = await read(lab, """<div role=listitem aria-posinset=27 aria-setsize=100>
        <button onclick="window.sent=true">Apply</button></div>""")
    original = lab.engine.actionable

    async def recycle(*args):
        await original(*args)
        await lab.page.locator("div").evaluate("e=>e.setAttribute('aria-posinset','28')")

    monkeypatch.setattr(lab.engine, "actionable", recycle)
    with pytest.raises(ValueError, match="changed"):
        await lab.act(choice(control(obs, "Apply")), {})
    assert not lab.engine.dispatch_started and not await lab.page.evaluate("Boolean(window.sent)")


async def test_trial_content_is_not_a_click_confirmation(lab, monkeypatch):  # noqa: F811
    obs = await read(lab, "<button>Send</button><output></output>")
    original = lab.engine.actionable

    async def change(*args):
        await original(*args)
        await lab.page.locator("output").evaluate("e=>e.textContent='Sent'")

    monkeypatch.setattr(lab.engine, "actionable", change)
    with pytest.raises(ValueError, match="Expected UI text"):
        await lab.act(choice(control(obs, "Send"), expected_text="Sent"), {})


async def test_label_identifies_exact_option_even_with_shared_value(lab):  # noqa: F811
    obs = await read(lab, """<select aria-label=Color>
        <option value=same>Blue</option><option value=same>Green</option></select>""")
    button = choice(control(obs, "Color"))
    options = {"allow_form_input": True}
    with pytest.raises(ValueError, match="ambiguous"):
        await lab.act(button.model_copy(update={"decision": "SELECT_OPTION", "option": "same"}), options)
    assert not lab.engine.dispatch_started
    state = await lab.act(button.model_copy(update={"decision": "SELECT_OPTION", "option": "Green"}), options)
    assert state["interaction"]["verified"] and await lab.page.locator("select").evaluate("e=>e.selectedIndex") == 1


async def test_fieldset_legends_distinguish_query_and_repetition(lab):  # noqa: F811
    obs = await read(lab, """<fieldset><legend>First</legend><button>View</button></fieldset>
        <fieldset><legend>Second</legend><button>View</button></fieldset>""")
    buttons = [e for e in obs["elements"] if e["role"] == "button"]
    assert len(buttons) == 2 and all(e["actionable"] for e in buttons)
    a, b = map(choice, buttons)
    assert action_signature(a, obs) != action_signature(b, obs)
    assert semantic_action_key(a.model_dump(), obs) != semantic_action_key(b.model_dump(), obs)
    lab.observer.request_controls(lab.page, "t1", "Second")
    assert control(await read(lab), "View")["context"]["legend"] == "Second"


async def test_shadow_suggestions_cannot_resolve_in_another_root(lab):  # noqa: F811
    await lab.page.set_content('<div id=results><div role=option>Unrelated</div></div><div id=host></div>')
    await lab.page.evaluate("""() => {
        const root=document.querySelector('#host').attachShadow({mode:'open'});
        root.innerHTML='<input type=search aria-controls=results><div id=results><div role=option>Local</div></div>';
    }""")
    field = lab.page.locator("input")
    assert await field.evaluate(SUGGESTIONS) == [{"label": "Local", "role": "option"}]
    assert not await field.evaluate(SUGGESTION_TARGET, "Unrelated")
    target = await field.evaluate_handle(SUGGESTION_TARGET, "Local")
    assert await target.evaluate("e=>e.innerText") == "Local"
    await target.dispose()


async def test_scoped_modal_blocks_directory_and_research(lab):  # noqa: F811
    await lab.page.set_content("""<main><p>Background evidence from an earlier page should not be included.</p>
      <table><tr><td>Item</td></tr></table></main>
      <dialog><button>Dismiss</button></dialog>""")
    await lab.page.locator("dialog").evaluate("d=>d.showModal()")
    await read(lab)
    lab.observer.request_controls(lab.page, "t1", "Dismiss")
    obs = await read(lab, directory="table", research=True)
    assert obs["observation_metrics"]["blocking_modal"]
    assert not obs.get("directory") and not obs.get("research_chunks")
    assert "Background" not in obs["text"]


async def test_duplicate_controlled_panels_do_not_verify(lab):  # noqa: F811
    obs = await read(lab, """<button aria-expanded=false aria-controls=panel
        onclick="this.ariaExpanded='true'">Open</button>
        <div id=panel>Item A</div><div id=panel hidden>Item B</div>""")
    with pytest.raises(ValueError, match="semantic control"):
        await lab.act(choice(control(obs, "Open")), {})


async def test_unconfirmed_write_retains_no_replay_signal(lab, fixture_server):  # noqa: F811
    page = lab.page
    lab.runner.policy = SimpleNamespace(check=Mock())
    await page.goto("http://127.0.0.1:8765/agent/form")
    await page.context.route("**/*", lab.route)
    writes = []
    page.on("response", lambda response: writes.append(response.status) if response.request.method == "POST" else None)
    obs = await read(lab, """<button onclick="fetch('/agent/form-result',{method:'POST',body:'name=Ada'})">
        Register</button>""")
    with pytest.raises(ValueError, match="Write dispatched"):
        await lab.act(choice(control(obs, "Register")), {})
    assert writes == [200] and lab.engine.dispatch_started
    assert lab.mutation is None and lab.egress_grant is None and lab.dispatched_write is None


@pytest.mark.parametrize("scripted", [True, False])
async def test_trial_fallback_cannot_verify_a_script_or_expected_text(lab, scripted, monkeypatch):  # noqa: F811
    from app.agent.interaction import ActionabilityTimeout

    handler = 'onclick="return false"' if scripted else ""
    obs = await read(lab, f'<a href="https://fixture.invalid/target" {handler}>Go</a>')

    async def trial(*args, **kwargs):
        raise ActionabilityTimeout("No pointer input")

    async def no_navigation(url):
        pytest.fail("Direct navigation cannot replace a script or an explicit confirmation")

    monkeypatch.setattr(lab.engine, "perform", trial)
    monkeypatch.setattr(lab, "navigate", no_navigation)
    with pytest.raises(ActionabilityTimeout):
        await lab.act(choice(control(obs, "Go"), expected_text=None if scripted else "Result"), {})


async def test_native_disclosure_and_pressed_state(lab):  # noqa: F811
    obs = await read(lab, """<details><summary>Fees</summary>Amount</details>
        <button aria-pressed=false onclick="this.ariaPressed='true'">Enable</button>""")
    summary = control(obs, "Fees")
    assert summary["expanded"] is False
    result = await lab.act(choice(summary), {})
    assert result["interaction"]["expected_control"] == {"state": "expanded", "value": True}
    obs = await read(lab)
    assert control(obs, "Fees")["expanded"] is True
    result = await lab.act(choice(control(obs, "Enable")), {})
    assert result["interaction"]["expected_control"] == {"state": "pressed", "value": True}


async def test_repeated_reads_do_not_refresh_evidence_age(lab, monkeypatch):  # noqa: F811
    from app.agent import semantic_observer

    clock = SimpleNamespace(monotonic=Mock(side_effect=[0.0, 0.5, 1.0, 1.0]), perf_counter=lambda: 0.0)
    monkeypatch.setattr(semantic_observer, "time", clock)
    await read(lab, "<main><p>Public documentation describes the entire process in detail.</p></main>", research=True)
    assert (await read(lab, research=True))["observation_metrics"]["evidence_cache_hit"]
    latest = await read(lab, research=True)
    assert not latest["observation_metrics"]["evidence_cache_hit"]
    assert latest["evidence_delta"]["unchanged"]


async def test_changed_modal_retries_under_the_current_scope(lab, monkeypatch):  # noqa: F811
    original = lab.observer.locate
    opened = False

    async def dialog(*args):
        nonlocal opened
        if not opened:
            opened = True
            await lab.page.locator("dialog").evaluate("d=>d.showModal()")
        return await original(*args)

    monkeypatch.setattr(lab.observer, "locate", dialog)
    obs = await read(lab, """<main><h1>Inventory</h1><table><tr><td>Original</td></tr></table></main>
        <dialog><h2>Review</h2><button>Close</button></dialog>""", structure=True)
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert obs["headings"] == ["Review"]
    assert not lab.observer.structural_groups


async def test_top_modal_follows_focus_instead_of_dom_order(lab):  # noqa: F811
    await lab.page.set_content("""<h1>Background</h1>
        <dialog><h2>Earlier</h2><button>Done</button></dialog>
        <dialog><h2>Current</h2><button>Cancel</button></dialog>""")
    await lab.page.evaluate("() => document.querySelectorAll('dialog').forEach(d=>d.showModal())")
    obs = await read(lab)
    assert obs["headings"] == ["Current"] and "Earlier" not in obs["text"]
    assert control(obs, "Cancel")["actionable"]
    assert control(obs, "Done")["blocked_by_modal"]
