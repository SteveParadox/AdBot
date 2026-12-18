"""Standalone rendered feedback conveys no permission to send an external request."""

import pytest

from test_environment_intelligence import choice, lab, read  # noqa: F401


@pytest.mark.browser
@pytest.mark.parametrize("change", [
    "policy", "options", "token", "denied", "action", "method", "override", "unconfirmed", "offline",
])
async def test_preview_cannot_cross_submission_boundary(lab, change):  # noqa: F811
    lab.runner.objective = "Choose my display preferences"
    if change in {"policy", "options", "token"}:
        setattr(lab.runner, change, {})
    if change == "denied":
        lab.runner.objective += " but do not save anything"
    requests = []

    async def observe(route):
        requests.append(route.request.method)
        await route.abort()

    await lab.page.route("**/*", observe)
    target = {"action": ' action="https://example.invalid/action"', "method": ' method="post"'}.get(change, "")
    override = ' formaction="https://example.invalid/action"' if change == "override" else ""
    snapshot = await read(lab, f"""<form {target} onsubmit="event.preventDefault();
            document.querySelector('div').textContent='Theme changed';
            fetch('https://example.invalid/action',{{method:'POST'}}).catch(()=>window.prevented=true)">
        <button{override}>Save preferences</button></form><div>No changes</div>""")
    target = next(row for row in snapshot["elements"] if row["name"] == "Save preferences")
    decision = choice(target, **({} if change == "unconfirmed" else {"expected_text": "Theme changed"}))
    if change == "offline":
        result = await lab.act(decision, {"allow_form_input": True})
        assert result["interaction"]["scope"] == "offline_preview"
        assert "write_response_status" not in result["interaction"]
        await lab.page.wait_for_function("window.prevented === true", timeout=1000)
    else:
        with pytest.raises(PermissionError):
            await lab.act(decision, {"allow_form_input": True})
        assert not lab.engine.dispatch_started
        assert await lab.page.locator("div").inner_text() == "No changes"
    assert not requests and lab.mutation is None
