"""Independent, seeded arithmetic and calendar controls. Generated variants are diagnostics only."""

import asyncio
from datetime import date, timedelta
from fractions import Fraction
import json
import math
from random import Random
import time
import common  # noqa: F401 - installs the selected snapshot
from app.cognition.solver import solve
from app.research.contracts import route, Question, Mode, DEFAULTS
from app.research.service import Research

seed = 20261217
# None means do not assert an independently verified complete result.
checks = [
    ("algebra", "Solve -3x + 4 < 7", "x > -1"),
    ("algebra", "Solve 3x - 4 <= 3x - 4", "All real numbers are solutions."),
    ("algebra", "Solve 2x + y = 5; x - y = 1", "x = 2, y = 1"),
    ("algebra", "Solve 2x + 2y = 10; x + y = 5", "Infinitely many solutions."),
    ("algebra", "Solve x + y = 10; x + y = 5", "No solution."),
    ("algebra", "Solve 2x + y = 10; x + z = 5; x + y + z = 9", "x = 3, y = 4, z = 2"),
    ("algebra", "Solve x/0 = 1", None),
    ("algebra", "Solve 1/2x = 5", None),
    ("algebra", "Solve x+X=5", None),
    ("arithmetic", "Compute 3.5 - 2 * (1 / 2 + 7)", "-23/2"),
    ("arithmetic", "Calculate 8 / (4 - 4)", None),
    ("arithmetic", "Calculate 1/3 * 3", "1"),
    ("aggregate", "What is the weighted mean of 10, 20 with weights 3, 1?", "25/2"),
    ("aggregate", "Compute the weighted average of 5, 8 with weights 0, 0", None),
    ("aggregate", "What is the median of -10, -3, 4, 18?", "1/2"),
    ("aggregate", "What is the mean of 1,250, 3,750?", None),
    ("ratio", "What is the percentage change from 5 to 4?", "-20%"),
    ("ratio", "What is the original value if a 20% decrease yields 80?", "100"),
    ("ratio", "What if 200 increases by 10% then decreases by 10%?", "198"),
    ("ratio", "What percent of 0 is 25?", None),
    ("ratio", "What is 2.5% of 200?", "5"),
    ("units", "Convert -40 °C to °F", "-40 °F"),
    ("units", "Convert 0 K to °C", "-5463/20 °C"),
    ("units", "Which is colder, 0 °C or 32 °F?", "Equal."),
    ("units", "Which is shorter, 30 min or 2 h?", "30 min"),
    ("units", "Which is larger, 1/4 or 25%?", "Equal."),
    ("units", "Convert -1 K to °C", None),
    ("units", "Convert 4 MG to kg", None),
    ("units", "Convert 1/2 kg to mg", "500000 mg"),
    ("time", "Convert 2026-11-01 01:30 America/New_York to UTC", None),
    ("time", "Convert 2026-03-08 02:30 America/New_York to UTC", None),
    ("time", "Convert 2011-12-30 12:00 Pacific/Apia to UTC", None),
    ("time", "Convert 2026-01-01 00:00 Asia/Kathmandu to UTC", "2025-12-31T18:15:00+00:00 UTC"),
    (
        "time",
        "Convert 2026-01-01 00:00 UTC to Pacific/Kiritimati",
        "2026-01-01T14:00:00+14:00 Pacific/Kiritimati",
    ),
    (
        "time",
        "How many hours elapsed between 2026-03-08 01:30 America/New_York and 2026-03-08 03:30 America/New_York?",
        "1 hour.",
    ),
    (
        "time",
        "How many hours elapsed between 2026-11-01 00:30 America/New_York and 2026-11-01 02:30 America/New_York?",
        "3 hours.",
    ),
    (
        "time",
        "How many minutes elapsed between 2026-04-05 01:00 Australia/Lord_Howe and 2026-04-05 02:00 Australia/Lord_Howe?",
        "90 minutes.",
    ),
    (
        "time",
        "What time is 2 elapsed hours after 2026-11-01 00:30 America/New_York?",
        "2026-11-01T01:30:00-05:00 America/New_York",
    ),
    (
        "time",
        "What time is 1 elapsed hour before 2026-03-08 03:30 America/New_York?",
        "2026-03-08T01:30:00-05:00 America/New_York",
    ),
    ("calendar", "What weekday is 2028-02-29?", "Tuesday"),
    ("calendar", "How many days between 1900-02-28 and 1900-03-01?", "1 days (elapsed calendar days)."),
    ("calendar", "How many days between 2000-02-28 and 2000-03-01?", "2 days (elapsed calendar days)."),
    ("calendar", "What date is 1 calendar day after 2028-02-28?", "2028-02-29"),
    ("calendar", "What date is 1 day before 0001-01-01?", None),
    ("calendar", "What day of the week is 2027-02-29?", None),
    ("ambiguous", "What is 2027-04-03?", None),
    ("ambiguous", "What is 03/04/2027?", None),
    ("ambiguous", "What is 03/04/27?", None),
    ("ambiguous", "What is 12-31-26?", None),
    ("logic", "Given Rain implies Wet; Rain, must Wet be true?", "Yes."),
    ("logic", "Given Rain implies Wet; not Wet, is Rain false?", "Yes."),
    ("logic", "Given Rain implies Wet; Wet, must Rain be true?", "No."),
    ("logic", "Given Rain implies Wet; Wet, is Rain true?", None),
    ("logic", "Given Rain implies Wet; Rain; not Wet, can Snow be true?", None),
    ("logic", "Given Rain xor Snow, if Rain is true, can Snow be true?", "No."),
    ("logic", "Given Rain xor Snow, if Rain is false, must Snow be true?", "Yes."),
    ("order", "Given A is earlier than B; C is after B, is A before C?", "Yes."),
    ("order", "Given X is heavier than Y; Z is heavier than X, is Y heavier than Z?", "No."),
    ("order", "Given X is heavier than Y; Z is earlier than X, is Y heavier than Z?", None),
    ("order", "Given A is north of B; B is north of C; C is north of A, is A north of C?", None),
    (
        "geography",
        "Which point is closer to (0, 179) by great-circle distance, (0, -178) or (0, 160)?",
        "The first point (latitude, longitude in degrees).",
    ),
    (
        "geography",
        "Which point lies farther south, (-35, 140) or (-40, 60)?",
        "The second point (latitude, longitude in degrees).",
    ),
    ("geography", "Which point is closer to (90, 0) by great-circle distance, (0, 1) or (0, 145)?", None),
    ("geography", "Which point lies farther north, (91, 0) or (-8, 25)?", None),
    (
        "geography",
        "Calculate the great-circle distance from (0, 0) to (0, 180) on a sphere of radius 6371 km",
        f"Approximately {math.pi * 6371:.3f} km (latitude, longitude in degrees).",
    ),
]


def variants():
    rand = Random(seed)
    for _ in range(40):
        x, y = rand.randint(-40, 40), rand.randint(-40, 40)
        while True:
            a, b, c, d = (rand.randint(1, 12) for _ in range(4))
            if a * d != b * c:
                break
        yield (
            "algebra",
            f"Solve {a}x + {b}y = {a * x + b * y}; {c}x + {d}y = {c * x + d * y}",
            f"x = {x}, y = {y}",
        )
        yield "algebra", f"Solve -{a}x + {b} >= {b - a * y}", f"x <= {y}"
        yield (
            "arithmetic",
            f"Compute ({x} + {a} / {b}) * {c} - {d}",
            str(Fraction((b * x + a) * c - b * d, b)),
        )
        yield (
            "aggregate",
            f"Compute the weighted average of {x}, {y} with weights {a}, {b}",
            str(Fraction(a * x + b * y, a + b)),
        )
        yield (
            "ratio",
            f"What if {a} increases by {b}% then decreases by {c}%?",
            str(Fraction(a * (100 + b) * (100 - c), 10000)),
        )
        start = date(rand.randint(1800, 2100), rand.randint(1, 12), rand.randint(1, 28))
        period = rand.randint(1, 500)
        end = start + timedelta(days=period - 1)
        weekdays = sum((start + timedelta(days=i)).isoweekday() < 6 for i in range(period))
        plural = "s" if weekdays != 1 else ""
        yield (
            "calendar",
            f"How many weekdays from {start} through {end}?",
            f"{weekdays} weekday{plural} (Monday to Friday, inclusive).",
        )
        yield "calendar", f"What date is {period - 1} days before {end}?", str(start)
        yield "units", f"Convert {x} °C to °F", f"{Fraction(9 * x + 160, 5)} °F"


async def evaluate(family, text, expected, generated):
    query = Question(question=text)
    intent, mode = route(query, [])
    solution = solve(text)
    data = dict(
        family=family,
        question=text,
        expected=expected,
        generated=generated,
        mode=mode,
        intent=intent,
        supported=solution is not None,
        observed=None,
    )
    if solution and mode == Mode.DIRECT:
        gate = asyncio.Event()
        gate.set()

        async def local_event(*args, **kwargs):
            pass

        async def forbidden(*args, **kwargs):
            raise AssertionError("Model use prohibited")

        task = Research(
            "review",
            query,
            mode,
            intent,
            DEFAULTS[mode],
            time.monotonic() + 45,
            [],
            local_event,
            gate,
            model=object(),
        )
        task.ask = forbidden
        result = await task.run()
        assert not result["metrics"]["model_calls"] and not result["metrics"]["search_requests"]
        if result["quality"] == "complete" and solution["status"] == "computed":
            data["observed"] = result["answer"]
        data.update(
            outcome=result.get("verification", {}).get("outcome"),
            quality=result["quality"],
            status=solution["status"],
            method=solution["method"],
        )
    data["matches"] = data["observed"] == expected
    return data


async def main():
    for generated, cases in ((False, checks), (True, variants())):
        for case in cases:
            print(json.dumps(await evaluate(*case, generated=generated), ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
