"""Only confirmation reads may be retried across a document transition."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import Error as BrowserError

from app.agent.interaction import InteractionEngine, VISIBLE_TEXT


@pytest.mark.parametrize("frame", [False, True])
async def test_confirmation_survives_document_transition_without_replaying_action(frame):
    engine = InteractionEngine(850)
    read = AsyncMock(side_effect=[
        BrowserError("Execution context was destroyed, most likely because of a navigation"),
        "Published", "Published\nNot published", "Published\nPublished",
    ])
    scope = SimpleNamespace(evaluate=read, is_closed=lambda: False)
    if frame:
        scope = SimpleNamespace(page=scope, evaluate=read)
    await engine.wait_for_confirmation(scope, "Published", 1)
    assert read.await_count == 4
    assert all(call.args == (VISIBLE_TEXT,) for call in read.await_args_list)
    assert not engine.dispatch_started
    assert engine.trace[0]["status"] == "completed"


@pytest.mark.parametrize(("closed", "message"), [
    (True, "Execution context was destroyed"), (False, "Frame has been detached"),
])
async def test_confirmation_propagates_closed_or_invalid_document(closed, message):
    engine = InteractionEngine(300)
    page = SimpleNamespace(evaluate=AsyncMock(side_effect=BrowserError(message)), is_closed=lambda: closed)
    with pytest.raises(BrowserError, match=message):
        await engine.wait_for_confirmation(page, "Published", 0)
    page.evaluate.assert_awaited_once()
    assert engine.trace[0]["status"] == "failed"
