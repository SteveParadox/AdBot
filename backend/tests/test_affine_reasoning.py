"""Recompute generated systems with an independent determinant formula."""

from fractions import Fraction
from random import Random

import pytest

from app.cognition.solver import solve


def test_small_systems_cross_checked_including_pivot_swaps_and_singularities():
    rng = Random(317)
    for _ in range(350):
        a, b, c, d, e, f = [rng.randrange(-4, 5) for _ in range(6)]
        question = f"Solve {a}x + {b}y = {c} and {d}x + {e}y = {f}"
        determinant = a * e - b * d
        if determinant:
            expected = f"x = {Fraction(c*e - b*f, determinant)}, y = {Fraction(a*f - c*d, determinant)}"
        elif (a * f != c * d or b * f != c * e or (not a and not b and c) or (not d and not e and f)):
            expected = "No solution."
        else:
            expected = "Infinitely many solutions."
        assert solve(question)["answer"] == expected, question


@pytest.mark.parametrize(("question", "answer"), [
    ("Solve z = 2(x + 1); x = 2", None),  # implicit multiplication by a group
    ("Solve z = 2*(x + 1); x = 2", "x = 2, z = 6"),
    ("Solve for x, y and z: z+2*y=1; z-3*x=2; y=1", "x = -1, y = 1, z = -1"),
    ("Solve 4*x+3*y=12; 4*x-3*y=6; 2*y=10", "No solution."),
    ("Solve 6x-11 < 2x+1", "x < 3"),
    ("Solve -4 < -6*y", "y < 2/3"),
    ("Solve -2x ≥ 5", "x <= -5/2"),
    ("Solve x-x ≤ 0", "All real numbers are solutions."),
    ("Solve 2*z > 2*z", "No solution."),
    ("Solve 2/3*x=5", "x = 15/2"),
    ("SOLVE 3X=9", "x = 3"),
    ("Solve x+X=4", None),
    ("Solve for x and y: x+Y=4; x-y=1", None),
    ("Calculate 2026-03-08", "2015"),
    ("What is 2026-03-08?", None),
    ("What is 15/12/2025?", None),
    ("What is 2026 - 03 - 08?", "2015"),
    ("Solve x/0=unknown", None),
    ("Solve x/0=1; 2*y=3?", "Division by zero is undefined."),
    ("Solve x + y = 3", None),
    ("Solve for x and y: 2x + z = 2 and y = 9", None),
    ("Solve x > y and y = 4", None),
    ("Solve x/--2x=1", None),
    ("Solve 4xy=8 and x=2", None),
    ("Solve x=2 and y=x*y", None),
    ("Solve 0 < x < 2", None),
    ("Calculate 1 / 0 then open the door", None),
    ("Calculate 2x + 3", None),
    ("Calculate " + "*".join(["9" * 24] * 7), None),
])
def test_symbolic_boundaries(question, answer):
    result = solve(question)
    if answer is None:
        assert result is None
    else:
        assert result["answer"] == answer
        assert result["status"] == ("unresolved" if "undefined" in answer else "computed")
