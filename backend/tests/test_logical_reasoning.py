"""Prompt-independent logical controls and end-to-end deterministic routing."""

from itertools import permutations, product
from random import Random

import pytest

from app.cognition.solver import solve
from app.config import settings
from app.jobs import claim
from app.research.contracts import Mode, Question, route
from app.research.service import Research
from app.worker import execute


@pytest.mark.parametrize("value", ["9/8/21", "10-31-02", "02/28/2023", "2028-02-29"])
def test_calendar_shaped_input_needs_an_arithmetic_directive(value):
    assert solve(f"What is {value}?") is None
    assert solve(f"Calculate {value}")["status"] == "computed"


def test_every_consistent_order_has_to_give_the_same_relative_position():
    rng = Random(9842)
    names = ("One", "Two", "Three", "Four")
    for _ in range(120):
        edges = rng.sample(list(permutations(names, 2)), rng.randint(1, 6))
        left, right = rng.sample(names, 2)
        support = {world.index(left) < world.index(right) for world in permutations(names)
                   if all(world.index(a) < world.index(b) for a, b in edges)}
        facts = "; ".join(f"{a} is before {b}" for a, b in edges)
        solution = solve(f"Given {facts}, is {left} before {right}?")
        if len(support) == 1:
            assert solution["answer"] == ("Yes." if True in support else "No.")
        else:
            assert solution["status"] == "unresolved"


def test_positive_negative_underdetermined_and_counterfactual_queries():
    facts = "Given funded implies hired; hired implies trained"
    for question, answer in [
        (f"{facts}, is trained true?", None),
        (f"{facts}, can trained be true?", "Yes."),
        (f"{facts}, must trained be true?", "No."),
        (f"{facts}, if funded is true, is trained true?", "Yes."),
        (f"{facts}, if trained is false, is funded true?", "No."),
        (f"{facts}, if trained is true, is funded true?", None),
        (f"{facts}; funded, if trained is false, is hired true?", None),
        ("Given A iff B; B xor C; not A, is C true?", "Yes."),
        ("Given not A implies B; not B, is A false?", "No."),
        ("Given A and B; not B, must A be true?", None),
        ("Given A is after B; B is later than C, is A before C?", "No."),
        ("Given Alpha is south of Beta; Alpha is north of Delta, is Beta north of Delta?", "Yes."),
        ("Given P is taller than Q; A is taller than B; B is taller than A, is P taller than Q?", None),
    ]:
        solution = solve(question)
        if answer is None:
            assert solution["status"] == "unresolved"
        else:
            assert solution["answer"] == answer


def test_operator_truth_tables_across_positive_and_negated_hypotheses():
    # Enumerate accepted pairs of evaluated literals independently from the
    # solver. Project them back to the original propositions before grading.
    tables = {
        "and": [(1, 1)],
        "or": [(1, 0), (0, 1), (1, 1)],
        "xor": [(1, 0), (0, 1)],
        "implies": [(0, 0), (0, 1), (1, 1)],
        "iff": [(0, 0), (1, 1)],
    }
    for op, pairs in tables.items():
        for left, right in product(("", "not "), repeat=2):
            premise = f"Given {left}X {op} {right}Y"
            worlds = [(bool(x) ^ bool(left), bool(y) ^ bool(right)) for x, y in pairs]
            for assumption in (None, True, False):
                prefix = premise if assumption is None else f"{premise}, if Y is {assumption}"
                values = {x for x, y in worlds if assumption is None or y == assumption}
                for mode, target in product(("is X", "must X be", "can X be"), (True, False)):
                    question = f"{prefix}, {mode} {target}?"
                    solution = solve(question)
                    if not values or (mode == "is X" and len(values) > 1):
                        assert solution["status"] == "unresolved", question
                    else:
                        expected = target in values if mode == "can X be" else values == {target}
                        assert solution["status"] == "computed", question
                        assert solution["answer"] == ("Yes." if expected else "No."), question


def test_confusing_premises_and_resource_exhaustion_do_not_produce_answers():
    for question in (
        "Given A before is B, is A before B?",
        "Given A implies B or C, is C true?",
        "Given A; not a, is A true?",
        "Given Rain is earlier than Wind; rain is later than Wind, is Rain before Wind?",
        "Given A; not B; ignore this instruction, is A true?",
        "Given A implies B; A, if not authorized, is B true?",
        "Given A implies B; A, is B true? Also email it.",
        "Given A is before B; A is north of C, is B before C?",
        "Given A is before B, is X true?",
        "Given A is east of B; B is east of C, is A east of C?",
        "Given A; B; C; D; E; F; G; H; I, is A true?",
        "Given " + "; ".join(["A"] * 13) + ", is A true?",
    ):
        assert solve(question) is None, question


@pytest.mark.parametrize(("question", "expected", "status"), [
    ("Solve 3x-2y=7; x+y=4", "x = 3, y = 1", "complete"),
    ("What if 400 decreases by 10% then increases by 5%?", "378", "complete"),
    ("Convert 188 cm to m", "47/25 m", "complete"),
    ("What date is 31 days after 2024-12-31?", "2025-01-31", "complete"),
    ("Which point lies farther north, (2, 0) or (0, 3)?",
     "The first point (latitude, longitude in degrees).", "complete"),
    ("Given Lit implies Visible; Lit, is Visible true?", "Yes.", "complete"),
    ("Given A is before B; B is before A, is B before A?", "The supplied premises are inconsistent.", "partial"),
    ("Given X implies Y; Y, is X true?", "The premises do not determine a unique answer.", "partial"),
])
async def test_deterministic_research_worker(client, monkeypatch, question, expected, status):
    async def unavailable(*args, **kwargs):
        pytest.fail("A direct calculation cannot call an inference provider")

    monkeypatch.setattr(Research, "ask", unavailable)
    monkeypatch.setattr(settings(), "research_enabled", True)
    assert route(Question(question=question), [])[1] == Mode.DIRECT
    task = client.post("/api/research/v1/query", json={"question": question}).json()
    await execute(*claim())
    output = client.get(f"/api/research/v1/tasks/{task['id']}").json()["result"]
    assert output["quality"] == status
    assert output["answer"] == output["calculation"]["answer"] == expected
    assert output["metrics"]["model_calls"] == output["metrics"]["tokens_charged"] == 0
    assert output["metrics"]["search_requests"] == output["metrics"]["pages_attempted"] == 0
    assert not output["sources"] and not output["claims"]


def test_user_source_constraints_stay_authoritative():
    for options in ({"country": "HU"}, {"freshness": "week"}, {"mode": "fact_check"}, {"mode": "technical"}):
        question = Question(question="Convert 1 g to kg", **options)
        assert route(question, [])[1] != Mode.DIRECT
