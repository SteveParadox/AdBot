"""A forced direct response is not a source or a completion receipt."""

from unittest.mock import AsyncMock

import pytest

from app.cognition import solver
from app.research.contracts import Direct, Mode, Question
from test_research_graph import research


@pytest.mark.parametrize("question,answer,outcome", [
    ("What is the inflation rate today?", "Inflation is 12 percent.", "insufficient_evidence"),
    ("Solve x*x=4", "The answer is ten.", "insufficient_evidence"),
    ("Draft a notice.", "The meeting starts at noon.", "insufficient_evidence"),
    ("Summarize my message.", None, "failed"),
])
async def test_direct_response_is_available_without_verification(monkeypatch, question, answer, outcome):
    # This route starts when the solver declines the input. Its supported
    # mathematical grammar can grow independently of this contract.
    monkeypatch.setattr(solver, "solve", lambda text: None)
    worker = research(mode=Mode.DIRECT)
    worker.question = Question(question=question, mode=Mode.DIRECT)
    worker.ask = AsyncMock(return_value=Direct(answer=answer) if answer else None)
    result = await worker.run()
    assert result["answer"] == (answer or "")
    assert result["quality"] == "partial"
    assert result["verification"] == {"outcome": outcome, "complete": False, "basis": "direct_generation"}
    assert not result["sources"] and not result["claims"]
    worker.ask.assert_awaited_once()


@pytest.mark.parametrize("question,outcome", [
    ("Calculate 1/2+3/4", "verified_complete"),
    ("Calculate 4/0", "unresolved"),
])
async def test_existing_exact_solver_has_an_explicit_verification_status(question, outcome):
    worker = research(mode=Mode.DIRECT)
    worker.question = Question(question=question, mode=Mode.DIRECT)
    worker.ask = AsyncMock()
    result = await worker.run()
    assert result["verification"] == {
        "outcome": outcome, "complete": outcome == "verified_complete", "basis": "deterministic_calculation",
    }
    assert result["metrics"]["model_calls"] == 0
    worker.ask.assert_not_awaited()
