"""Real Chromium input and destructive-action guards on local inline pages."""
import json
from unittest.mock import AsyncMock

import pytest

from app.agent.memory import semantic_action_key
from app.agent.progress import action_signature
from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


@pytest.mark.parametrize("selector,css", [
    ("button", "clip-path:inset(100%)"),
    ("button", "filter:opacity(0)"),
    ("span", "color:transparent"),
    ("span", "font-size:0"),
])
async def test_unpainted_labels_disable_targets_between_observation_and_dispatch(lab, selector, css):  # noqa: F811
    obs = await read(lab, '<button onclick="document.title=1"><span>Change</span></button>')
    target = choice(control(obs, "Change"))
    await lab.page.locator(selector).evaluate("(e,css)=>e.style.cssText=css", css)
    with pytest.raises(ValueError, match="changed|hidden|stale"):
        await lab.observer.resolve(target, lab.page, lab.active)
    assert not any(e["actionable"] for e in (await read(lab))["elements"])
    assert not await lab.page.title()


async def test_visible_controls_keep_accessible_icon_and_decorative_labels(lab):  # noqa: F811
    obs = await read(lab, """<button><span aria-hidden=true>+</span> Add</button>
        <button aria-label="Inspect"><svg width="8" height="8"><circle r="4" cx="4" cy="4"/></svg></button>
        <input value="North" aria-invalid="true" aria-errormessage="message" aria-label="Zone">
        <div id=message style="color:transparent">Invalid area</div>""")
    assert control(obs, "Add")["actionable"] and control(obs, "Inspect")["actionable"]
    assert not control(obs, "Zone")["validation_message"]


@pytest.mark.parametrize("html,label", [
    ('<ul><li><span>East</span>{a}</li><li><span>West</span>{b}</li></ul>', "item_label"),
    ('<table><tr><td>East</td><td>{a}</td></tr><tr><td>West</td><td>{b}</td></tr></table>', "item_label"),
    ('<table><tr><th scope=col>East</th><th scope=col>West</th></tr>'
     '<tr><td>{a}</td><td>{b}</td></tr></table>', "column_header"),
])
async def test_record_label_scopes_action_query_and_repeated_work(lab, html, label):  # noqa: F811
    def button(location):
        return f'<button onclick="document.title=\'{location}\'">View</button>'

    obs = await read(lab, html.format(a=button("East"), b=button("West")))
    buttons = [e for e in obs["elements"] if e["role"] == "button"]
    assert len(buttons) == 2 and all(e["actionable"] for e in buttons)
    a, b = map(choice, buttons)
    assert action_signature(a, obs) != action_signature(b, obs)
    assert semantic_action_key(a.model_dump(), obs) != semantic_action_key(b.model_dump(), obs)
    lab.observer.request_controls(lab.page, "t1", "West")
    item = control(await read(lab), "View")
    assert item["context"][label] == "West"
    await lab.act(choice(item), {})
    assert await lab.page.title() == "West"


@pytest.mark.parametrize("div", [
    '<span>Shared</span>',
    '<span hidden>Hidden region</span>',
    '<span style="opacity:0">Unobserved</span>',
    '<span aria-hidden=true>Unavailable</span>',
    '<span><input value="Another region"></span>',
])
async def test_opaque_ids_and_unavailable_context_leave_duplicate_choices_ambiguous(lab, div):  # noqa: F811
    rows = "".join(f'<li>{div}<button id="btn-{i}" data-testid="test-{i}">Choose</button></li>' for i in (1, 2))
    obs = await read(lab, f"<ul>{rows}</ul>")
    choices = [e for e in obs["elements"] if e["role"] == "button"]
    assert len(choices) == 2 and all(e["ambiguous"] for e in choices)
    with pytest.raises(ValueError, match="Ambiguous"):
        await lab.act(choice(choices[0]), {})
    assert not lab.engine.dispatch_started


async def test_late_recycle_after_trial_withholds_input(lab, monkeypatch):  # noqa: F811
    obs = await read(lab, """<ul><li><span>Station one</span>
        <button onclick="document.title='sent'">Open</button></li></ul>""")
    previous, calls = lab.engine.state, 0

    async def state(page):
        nonlocal calls
        calls += 1
        result = await previous(page)
        if calls == 2:
            await page.locator("span").evaluate("s=>s.textContent='Station two'")
        return result

    monkeypatch.setattr(lab.engine, "state", state)
    with pytest.raises(ValueError, match="changed|replaced"):
        await lab.act(choice(control(obs, "Open")), {})
    assert calls == 2 and not lab.engine.dispatch_started
    assert await lab.page.title() != "sent"


@pytest.mark.parametrize("change", [
    "document.querySelector('p').textContent='Changed effect'",
    "document.querySelector('#pane').outerHTML='<span id=pane>Other</span>'",
    "document.querySelector('button').formMethod='post'",
    "document.querySelector('button').setAttribute('form','other')",
    "document.querySelector('[type=hidden]').value='changed'",
    "document.querySelector('form').appendChild(document.createElement('input'))",
])
async def test_current_form_and_relationships_must_match_the_observation(lab, change):  # noqa: F811
    obs = await read(lab, """<form id=old>
        <input type=hidden value=private-original><input aria-label=Address>
        <button aria-describedby=help aria-controls=pane>Submit</button></form>
        <form id=other></form><p id=help>Confirm order</p><div id=pane>Items</div>""")
    target = control(obs, "Submit")
    assert "private-original" not in json.dumps(obs)
    assert "association" not in target
    await lab.observer.resolve(choice(target), lab.page, "t1")
    await lab.page.evaluate(change)
    with pytest.raises(ValueError, match="changed"):
        await lab.act(choice(target), {})
    assert not lab.engine.dispatch_started
    assert "private-original" not in json.dumps(lab.engine.trace)


async def test_frame_labels_are_part_of_identity_and_scope(lab):  # noqa: F811
    obs = await read(lab, '<iframe title="Outlet" srcdoc="<button>Review</button>"></iframe>')
    target = control(obs, "Review")
    assert target["frame"]["path"] == ["Outlet"]
    await lab.page.locator("iframe").evaluate("n=>n.title='Imports'")
    with pytest.raises(ValueError, match="Frame changed"):
        await lab.observer.resolve(choice(target), lab.page, "t1")
    lab.observer.request_controls(lab.page, "t1", "Imports")
    refreshed = control(await read(lab), "Review")
    assert refreshed["frame"]["path"] == ["Imports"]


async def test_effective_submitter_metadata_and_error_reference(lab):  # noqa: F811
    obs = await read(lab, """<form action="https://example.test/view">
        <input aria-invalid=true aria-label=Code aria-describedby="help message">
        <p id=help>Ordinary instructions</p><p role=alert id=message>Unknown code</p>
        <button formaction="https://example.test/commit" formmethod=post>Confirm</button></form>""")
    assert control(obs, "Code")["validation_message"] == "Unknown code"
    button = control(obs, "Confirm")
    assert button["form"]["action"] == "https://example.test/commit"
    assert button["form"]["method"] == "POST"
    lab.runner.permitted = AsyncMock()
    with pytest.raises(ValueError, match="validation"):
        await lab.act(choice(button), {})
    lab.runner.permitted.assert_not_called()


@pytest.mark.parametrize("layout", [
    '<table><tr><th scope=col colspan=2>Group</th></tr><tr><td>{}</td><td>{}</td></tr></table>',
    '<table><tr><th scope=col>A</th><th scope=col>A</th></tr><tr><td>{}</td><td>{}</td></tr></table>',
])
async def test_inconclusive_column_names_never_resolve_by_position(lab, layout):  # noqa: F811
    button = "<button>Open</button>"
    obs = await read(lab, layout.format(button, button))
    assert all(e["ambiguous"] for e in obs["elements"] if e["role"] == "button")
