import pytest

from app.cognition.solver import solve
from app.config import settings
from app.jobs import claim
from app.research.contracts import Mode, Question, route
from app.worker import execute


@pytest.mark.parametrize("question, expected", [
    ("Calculate (2+3) * -4 + 48 / 2", "4"),
    ("What is 1 / 3 + 2 / 3?", "1"),
    ("Calculate 0.1+0.2", "3/10"),
    ("Solve 2x + 3 = 11", "x = 4"),
    ("Solve for x: (x + 1) / 2 = 3*x", "x = 1/5"),
    ("Solve x + 1 = x", "No solution."),
    ("Solve x = x", "All real numbers are solutions."),
    ("What if 300 decreases by 14%?", "258"),
    ("What is 15% of 240?", "36"),
    ("How many days between 2024-02-28 and 2024-03-01?", "2 days (elapsed calendar days)."),
    ("Convert 2026-12-17 00:25 Africa/Lagos to UTC", "2026-12-16T23:25:00+00:00 UTC"),
])
def test_direct_routing_and_exact_results(question, expected):
    assert route(Question(question=question), [])[1] == Mode.DIRECT
    result = solve(question)
    assert result["answer"] == expected
    assert result["status"] == "computed"


@pytest.mark.parametrize("question", [
    "Calculate 1 /0+", "Solve 1/2x=3", "Calculate (2*3)**20", "Calculate __import__('os')", "Calculate 100 USD in EUR",
    "Calculate 2+2 then describe the outcome", "Calculate 7 2", "Solve x*x=4", "Solve 1/x=2",
    "Calculate " + "2*" * 50 + "3", "Calculate " + "(" * 20 + "2" + ")" * 20,
    "Days between 2024-02-32 and 2025-05-02", "Convert 2026-01-01 00:00 ../UTC to UTC",
])
def test_abstain_on_invalid_or_out_of_scope(question):
    assert solve(question) is None


def test_dst_gaps_and_folds_require_clarification():
    for local in ["2025-11-02 01:30", "2025-03-09 02:30"]:
        result = solve(f"Convert {local} America/New_York to Africa/Lagos")
        assert result["status"] == "unresolved"
    assert solve("Calculate 3/0")["status"] == "unresolved"
    assert route(Question(question="Calculate 3+4", mode="fact_check"), [])[1] == Mode.FACT_CHECK


@pytest.mark.parametrize("question, quality", [("Calculate 3/0", "partial"), ("Solve 2x + 1 = 9", "complete")])
async def test_solver_end_to_end_without_inference(client, monkeypatch, question, quality):
    monkeypatch.setattr(settings(), "research_enabled", True)
    task = client.post("/api/research/v1/query", json={"question": question}).json()
    await execute(*claim())
    record = client.get(f"/api/research/v1/tasks/{task['id']}").json()["result"]
    assert record["metrics"]["model_calls"] == record["metrics"]["tokens_charged"] == 0
    assert record["quality"] == quality
    assert record["calculation"] == solve(question)
    assert not record["sources"]
