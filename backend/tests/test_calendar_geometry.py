"""Check ISO calendar arithmetic and coordinate inference against alternate formulas."""

from datetime import date, timedelta
from math import asin, cos, radians, sin, sqrt
from random import Random

from app.cognition.solver import solve


def test_absolute_instants_and_wall_clock_discontinuities():
    for question, expected in [
        ("What time is 1 elapsed hour after 2025-11-02 00:15 America/New_York?",
         "2025-11-02T01:15:00-04:00 America/New_York"),
        ("What time is 2 elapsed hours after 2025-11-02 00:15 America/New_York?",
         "2025-11-02T01:15:00-05:00 America/New_York"),
        ("What time is 30 elapsed minutes after 2025-10-05 01:45 Australia/Lord_Howe?",
         "2025-10-05T02:45:00+11:00 Australia/Lord_Howe"),
        ("How many seconds elapsed between 2026-02-19 06:00 Asia/Kathmandu and 2026-02-19 00:15 UTC?", "0 seconds."),
        ("How many hours elapsed between 2026-02-19 06:00 UTC and 2026-02-19 06:00 Asia/Kathmandu?", "23/4 hours."),
    ]:
        assert solve(question)["answer"] == expected
    for stamp in ("2025-10-05 02:15", "2025-04-06 01:45"):
        query = f"What time is 3 elapsed hours after {stamp} Australia/Lord_Howe?"
        assert solve(query)["status"] == "unresolved"


def test_weekdays_inclusive_match_daywise_counter():
    first = date(2024, 2, 23)
    for day in range(7):
        start = first + timedelta(days=day)
        for span in (0, 1, 2, 6, 7, 8, 366, 738):
            end = start + timedelta(days=span)
            weekdays = sum((start + timedelta(days=i)).weekday() < 5 for i in range(span+1))
            answer = solve(f"How many weekdays from {start} through {end}?")
            assert int(answer["answer"].split()[0]) == weekdays


def test_random_great_circle_distances_use_the_specified_spherical_radius():
    rng = Random(816)
    for _ in range(180):
        points = [(rng.randrange(-90, 91), rng.randrange(-180, 181)) for _ in range(2)]
        a, b = points
        lat1, lon1 = map(radians, a)
        lat2, lon2 = map(radians, b)
        h = sin((lat2 - lat1)/2)**2 + cos(lat1)*cos(lat2)*sin((lon2 - lon1)/2)**2
        angle = 2 * asin(sqrt(min(1, h)))
        radius = rng.randint(1000, 7000)
        query = f"What is the great-circle distance from {a} to {b} on a sphere of radius {radius} km?"
        result = solve(query)
        assert result["status"] == "computed" and "Approximately" in result["answer"]
        assert abs(float(result["answer"].split()[1]) - radius * angle) <= 0.000500001


def test_poles_antimeridian_and_ambiguous_distances():
    for origin, a, b, expected in [
        ("(0, -179.9)", "(0, 178)", "(0, -170)", "first"),
        ("(10, 80)", "(-10, -100)", "(9, 81)", "second"),
        ("(0, 0)", "(0, -180)", "(0, 180)", None),
        ("(90, 55)", "(30, -170)", "(30, 22)", None),
        ("(-90, 55)", "(-89.99999999, -10)", "(-89.99999999, 0)", None),
    ]:
        answer = solve(f"Which point is closer to {origin} by great-circle distance, {a} or {b}?")
        if expected:
            assert expected in answer["answer"]
        else:
            assert answer["status"] == "unresolved"


def test_unknown_calendars_locations_and_follow_on_actions_are_out_of_scope():
    for query in (
        "What date is 5 working days before 2030-01-01?", "What weekday is 1900-02-29?",
        "What time is 6 elapsed hours before 0001-01-01 01:00 UTC?",
        "How many weekdays from 2024-10-01 through 2024-09-01?",
        "What date is 3 days before 2026-02-01 excluding local holidays?",
        "Convert 2026-07-05 11:30 Somewhere/Not_a_zone to UTC",
        "Convert 2026-07-05 11:30 Africa/Lagos to ../Europe/London",
        "Convert 2026-07-05 11:30 right/Europe/London to UTC",
        "Which point lies farther east, (0, -180) or (0, 180)?",
        "Which point lies farther north, (90.00000001, 0) or (80, 0)?",
        "Which point lies farther north, (20, 0) or (80, 0)? Then save the answer.",
        "What is the great-circle distance from (0,0) to (0,90) on a sphere of radius 0 km?",
        "What is the distance from (10, 20) to (30, 40) by car?",
    ):
        assert solve(query) is None, query
