"""Change inline controls between Playwright calls, without clocks or remote pages."""

import json

from playwright.async_api import JSHandle, Locator
import pytest

from test_environment_intelligence import choice, control, lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


def after_location(controller, monkeypatch, change, *, repeated=False):
    locate = controller.observer.locate
    changed = False

    async def intervene(*args):
        nonlocal changed
        result = await locate(*args)
        if not changed or repeated:
            changed = True
            await controller.page.evaluate(change)
        return result

    monkeypatch.setattr(controller.observer, "locate", intervene)


@pytest.mark.parametrize("change", [
    "button.replaceWith(button.cloneNode(true))",
    "button.setAttribute('aria-pressed','true')",
    "document.querySelector('input').value='new-hidden-value'",
    "document.querySelector('#panel').replaceWith(document.querySelector('#panel').cloneNode(true))",
])
async def test_late_control_change_requires_a_fresh_read(lab, monkeypatch, change):  # noqa: F811
    after_location(lab, monkeypatch, f"() => {{const button=document.querySelector('button');{change}}}")
    obs = await read(lab, """<form><input type=hidden value=old-hidden-value>
        <button aria-controls="panel">Preview</button></form><div id="panel">Before</div>""")
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert "hidden-value" not in json.dumps(obs)
    await lab.observer.resolve(choice(control(obs, "Preview")), lab.page, "t1")


async def test_continually_recycled_target_is_withheld(lab, monkeypatch):  # noqa: F811
    after_location(lab, monkeypatch, """() => {
        const button=document.querySelector('button');
        button.replaceWith(button.cloneNode(true));
    }""", repeated=True)
    obs = await read(lab, "<button>View</button>")
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert obs["observation_metrics"]["changed_during_inspection"] == 1
    assert not obs["elements"] and not lab.observer.registry


async def test_late_duplicate_is_reported_as_ambiguous(lab, monkeypatch):  # noqa: F811
    after_location(lab, monkeypatch, "document.body.append(document.querySelector('button').cloneNode(true))")
    obs = await read(lab, "<button>Inspect</button>")
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert len(obs["elements"]) == 2
    assert all(e["ambiguous"] and not e["actionable"] for e in obs["elements"])


async def test_frame_hidden_late_cannot_contribute_controls(lab, monkeypatch):  # noqa: F811
    after_location(lab, monkeypatch, "document.querySelector('iframe').hidden=true")
    obs = await read(lab, '<iframe title="Invoices" srcdoc="<button>Inspect</button>"></iframe>')
    assert not obs["elements"]
    assert obs["observation_metrics"]["blocked_frames"] == 1


async def test_modal_retry_preserves_requested_control_window(lab, monkeypatch):  # noqa: F811
    await read(lab, """<button>Review order</button>
        <dialog><button>Review details</button><button>Close</button></dialog>""")
    after_location(lab, monkeypatch, "document.querySelector('dialog').showModal()")
    lab.observer.request_controls(lab.page, "t1", "Review")
    obs = await read(lab)
    assert [e["name"] for e in obs["elements"] if e["role"] == "button"] == ["Review details"]
    assert obs["observation_metrics"]["expansion"] == "matched"
    assert obs["observation_metrics"]["read_attempts"] == 2


async def test_first_use_cannot_bind_a_same_label_clone(lab):  # noqa: F811
    target = control(await read(lab, "<button>Inspect</button>"), "Inspect")
    await lab.page.locator("button").evaluate("b=>b.replaceWith(b.cloneNode(true))")
    with pytest.raises(ValueError, match="changed or detached"):
        await lab.observer.resolve(choice(target), lab.page, "t1")
    assert not lab.engine.dispatch_started


async def test_document_root_change_does_not_keep_old_control_authority(lab):  # noqa: F811
    target = control(await read(lab, "<button>Inspect</button>"), "Inspect")
    await lab.page.evaluate("""() => {
        const root = document.createElement('html');
        root.appendChild(document.body);
        document.documentElement.replaceWith(root);
    }""")
    with pytest.raises(ValueError, match="changed"):
        await lab.observer.resolve(choice(target), lab.page, "t1")
    assert control(await read(lab), "Inspect")["node_token"] != target["node_token"]


async def test_semantic_duplicate_during_native_read_cannot_be_dispatched(lab, monkeypatch):  # noqa: F811
    target = control(await read(lab, "<button>Inspect</button>"), "Inspect")
    await lab.observer.resolve(choice(target), lab.page, "t1")
    snapshot = Locator.aria_snapshot

    async def duplicate_after_lookup(*args, **kwargs):
        result = await snapshot(*args, **kwargs)
        await lab.page.evaluate("document.body.append(document.querySelector('button').cloneNode(true))")
        return result

    monkeypatch.setattr(Locator, "aria_snapshot", duplicate_after_lookup)
    with pytest.raises(ValueError, match="changed|Ambiguous"):
        await lab.observer.resolve(choice(target), lab.page, "t1")
    assert not lab.engine.dispatch_started


async def test_host_hidden_during_native_resolution_cannot_be_dispatched(lab, monkeypatch):  # noqa: F811
    obs = await read(lab, '<iframe title="Inbox" srcdoc="<button>Open</button>"></iframe>')
    snapshot = Locator.aria_snapshot

    async def hide_after_lookup(*args, **kwargs):
        result = await snapshot(*args, **kwargs)
        await lab.page.locator("iframe").evaluate("host=>host.hidden=true")
        return result

    monkeypatch.setattr(Locator, "aria_snapshot", hide_after_lookup)
    with pytest.raises(ValueError, match="Frame changed"):
        await lab.observer.resolve(choice(control(obs, "Open")), lab.page, "t1")
    assert not lab.engine.dispatch_started


async def test_missing_window_stops_queuing_reads_before_retry(lab, monkeypatch):  # noqa: F811
    snapshot = Locator.aria_snapshot
    calls = 0

    async def disappear(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            await lab.page.evaluate("document.body.replaceChildren()")
        return await snapshot(*args, **{**kwargs, "timeout": 80})

    monkeypatch.setattr(Locator, "aria_snapshot", disappear)
    obs = await read(lab, "".join(f"<button>Open {i}</button>" for i in range(40)))
    assert not obs["elements"]
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert calls <= 8


async def test_only_used_controls_get_handles_and_revalidation_reuses_identity(lab, monkeypatch):  # noqa: F811
    get_handle = JSHandle.evaluate_handle
    calls = 0

    async def count(*args, **kwargs):
        nonlocal calls
        calls += 1
        return await get_handle(*args, **kwargs)

    monkeypatch.setattr(JSHandle, "evaluate_handle", count)
    obs = await read(lab, "".join(f"<button>Open {i}</button>" for i in range(40)))
    assert calls == 0 and not lab.observer.bindings
    target = choice(control(obs, "Open 13"))
    first = await lab.observer.resolve(target, lab.page, "t1")
    second = await lab.observer.resolve(target, lab.page, "t1")
    assert calls == 1 and first[2] is second[2]
    await read(lab)
    assert not lab.observer.bindings


async def test_inflight_resolution_cannot_publish_to_a_new_snapshot(lab, monkeypatch):  # noqa: F811
    target = choice(control(await read(lab, "<button>Inspect</button>"), "Inspect"))
    get_handle = JSHandle.evaluate_handle

    async def supersede(*args, **kwargs):
        result = await get_handle(*args, **kwargs)
        monkeypatch.setattr(JSHandle, "evaluate_handle", get_handle)
        await read(lab)
        return result

    monkeypatch.setattr(JSHandle, "evaluate_handle", supersede)
    with pytest.raises(ValueError, match="changed"):
        await lab.observer.resolve(target, lab.page, "t1")
    assert not lab.observer.bindings
