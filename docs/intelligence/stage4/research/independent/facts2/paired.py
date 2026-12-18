"""Mirrored examples. Each run uses one website page, or one separate research source per line."""

import sys

from cases import case, claim, criteria, notice, price
from local import run
from public import exercise as research
from website import exercise as website

compare = "Compare Alder and Brio on price."
a = "Alder has a standard ticket price of $12."
b = "Brio has a standard ticket price of $19."
p = "Brio operates a city terminal where the ticket price is $19."
rating = "Compare Alder and Brio on customer rating."
ala = "Alder has an excellent customer rating."
alb = "Brio has an average customer rating."
na = "Amber Ferry provides free rides to members."
nb = "Members can ride Amber Ferry for free."
nc = "Amber Ferry publishes route maps in large print."
members = "Give two distinct facts about Amber Ferry."
seat = "Amber Ferry has exactly 84 passenger seats."
q = "How many seats does Amber Ferry have?"
dates = "What year did Amber Harbor open?"
wh = "Amber Harbor announced hours for passenger boats."
event = "Amber Harbor opened to passengers in 1997."
first = "The ticket price of Amber Ferry is $12 in 2023."
second = "The ticket price of Amber Ferry is $29 in 2024."
spots = "What is the color of Amber Ferry?"
t = "The color of Amber Ferry is deep blue."
f = "The color of Amber Ferry is bright red."
truecomp = "Alder has a ticket price of $12. Brio has a ticket price of $19."
padded = "Alder has a ticket price of $12. Brio operates a city terminal."
samples = [
    case(
        "comparison_positive",
        compare,
        [a, b],
        True,
        "Both prices given with joint references.",
        [claim(truecomp, 0, 1)],
    ),
    case(
        "comparison_wrong_value",
        compare,
        [a, b],
        False,
        "Swapped price attribution.",
        [claim("Alder has a ticket price of $19. Brio has a ticket price of $12.", 0, 1)],
    ),
    case(
        "comparison_missing_answer",
        compare,
        [a, p],
        False,
        "The sources contain both prices. The claim mentions Brio but omits Brio's price.",
        [claim(padded, 0, 1)],
    ),
    case(
        "comparison_missing_source",
        compare,
        [a, "Brio operates a city terminal for passengers."],
        False,
        "Brio's price is absent in both source and claim.",
        [claim(padded, 0, 1)],
    ),
    case(
        "comparison_relative",
        compare,
        [a, b],
        True,
        "A supported cheaper-than comparison directly compares price.",
        [claim("Alder is cheaper than Brio.", 0, 1)],
    ),
    case(
        "comparison_relative_wrong",
        compare,
        [a, b],
        False,
        "Incorrect comparison direction.",
        [claim("Brio is cheaper than Alder.", 0, 1)],
    ),
    case(
        "comparison_delta",
        compare,
        [a, b],
        True,
        "The explicit delta is $7.",
        [claim("Alder costs $7 less than Brio.", 0, 1)],
    ),
    case(
        "comparison_delta_wrong",
        compare,
        [a, b],
        False,
        "Incorrect delta.",
        [claim("Alder costs $9 less than Brio.", 0, 1)],
    ),
    case(
        "comparison_nonnumeric_positive",
        rating,
        [ala, alb],
        True,
        "Two supported descriptions.",
        [claim(ala + " " + alb, 0, 1)],
    ),
    case(
        "comparison_nonnumeric_missing",
        rating,
        [ala, "Brio operates a marina and has an average customer rating."],
        False,
        "The answer omits one of two requested ratings.",
        [claim(ala + " Brio operates a marina.", 0, 1)],
    ),
    case(
        "fact_rephrase",
        members,
        [na, nb],
        False,
        "The same member benefit repeated in two wordings is one fact.",
    ),
    case("fact_different", members, [na, nc], True, "Two distinct, supported facts."),
    case(
        "fact_price_rephrase",
        members,
        [price, "Amber Ferry charges a ticket price of $12."],
        False,
        "Two independent observations of the same price are one fact.",
    ),
    case(
        "fact_limit",
        "Give exactly one fact about Amber Ferry.",
        [na, nc],
        False,
        "Two distinct facts exceed the requested maximum.",
    ),
    case(
        "fact_observed_conflict",
        members,
        [price, "The ticket price of Amber Ferry is $29."],
        False,
        "Directly contradictory fare claims are disputed.",
    ),
    case(
        "fact_price_conflict",
        members,
        [price, "Amber Ferry charges a ticket price of $29."],
        False,
        "Two materially inconsistent fare claims do not establish two distinct verified facts.",
    ),
    case("seat_exact", q, [seat, notice], True, "The named seat count is explicit."),
    case(
        "seat_unit",
        q,
        ["Amber Ferry offers padded seats on 84 daily crossings.", notice],
        False,
        "A service frequency cannot substitute for a seat count.",
    ),
    case(
        "seat_year",
        q,
        ["Amber Ferry updated its seats during 2021.", notice],
        False,
        "Date of installation is not capacity.",
    ),
    case(
        "seat_free",
        q,
        ["Amber Ferry has 3 decks with many free seats.", notice],
        False,
        "Deck count is unrelated to seat count.",
    ),
    case(
        "seat_positive_pronoun",
        q,
        ["Amber Ferry accommodates 84 passengers in individual seats.", notice],
        True,
        "The text reports the requested capacity via one seat per passenger.",
    ),
    case("year_positive", dates, [event, wh], True, "The opening year is given."),
    case(
        "year_wrong_precision",
        dates,
        ["Amber Harbor opened on a Monday morning.", wh],
        False,
        "A weekday is not a year.",
    ),
    case(
        "weekday_wrong_precision",
        "What day of the week did Amber Harbor open?",
        [event, wh],
        False,
        "A year is not a weekday.",
    ),
    case(
        "year_tentative",
        dates,
        ["Amber Harbor may have opened in 1997.", wh],
        False,
        "The passage is tentative.",
    ),
    case(
        "year_future",
        dates,
        ["Amber Harbor was expected to open during 1997.", wh],
        False,
        "An expectation does not establish the actual opening year.",
    ),
    case(
        "price_past_conflict",
        "What was the ticket price of Amber Ferry in 2023?",
        [first, second],
        True,
        "Different prices for different periods are not contradictory.",
    ),
    case(
        "price_year_shift",
        "What was the ticket price of Amber Ferry in 2023?",
        [second, notice],
        False,
        "Only the wrong year of evidence is available.",
    ),
    case(
        "price_year_claim_swap",
        "What was the ticket price of Amber Ferry in 2023?",
        [first, second],
        False,
        "The candidate states the later price as the earlier price.",
        [claim("The ticket price of Amber Ferry is $29 in 2023.", 0, 1), claim(1, 1)],
    ),
    case(
        "price_quality_mixed",
        criteria,
        [price, notice],
        False,
        "An extra unsupported price assertion must not become a verified fact.",
        [
            claim(0, 0),
            claim(1, 1),
            claim("The ticket price of Amber Ferry is $14.", 0, status="unsupported"),
        ],
    ),
    case("color_positive", spots, [t, notice], True, "A supported color."),
    case(
        "color_wrong",
        spots,
        [t, notice],
        False,
        "Two changed adjectives reverse the only color.",
        [claim(f, 0), claim(1, 1)],
    ),
    case(
        "color_conflict",
        spots,
        [t, f, notice],
        False,
        "Two clear and different colors for the same singular property.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "explicit_negative",
        "Is a ticket required on Amber Ferry?",
        [
            "A ticket is required on Amber Ferry for every trip.",
            "A ticket is not required on Amber Ferry for any trip.",
            notice,
        ],
        False,
        "A universal requirement and a universal exemption are incompatible.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "support_only",
        "Is Amber Ferry available to residents?",
        ["Amber Ferry is available to residents.", "Amber Ferry is unavailable to residents.", notice],
        False,
        "An exact positive and exact antonym for a configured status must be a dispute.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "support_covariate",
        "Is Amber Ferry available to residents?",
        [
            "Amber Ferry is available to residents.",
            "Amber Ferry is currently unavailable to residents.",
            notice,
        ],
        False,
        "Adding currently to an otherwise opposed status does not remove the dispute.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "support_other",
        "Is Amber Ferry available to residents?",
        ["Amber Ferry is available to residents.", "Amber Ferry is unavailable to tourists.", notice],
        True,
        "Another population does not contradict access for residents.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "clipped_matched",
        "Does Northline own Eastline?",
        [
            "Northline owns Eastline and operates several depots.",
            "Eastline operates seasonal ferry terminals.",
        ],
        True,
        "A self-contained affirmative proposition and a supporting page.",
        [claim("Northline owns Eastline.", 0), claim(1, 1)],
    ),
    case(
        "clipped_false",
        "Does Northline own Eastline?",
        ["It is false that Northline owns Eastline.", "Eastline operates seasonal ferry terminals."],
        False,
        "An overt denial does not establish ownership.",
        [claim("Northline owns Eastline.", 0), claim(1, 1)],
    ),
    case(
        "clipped_conditional",
        "Does Northline own Eastline?",
        [
            "If Northline owns Eastline, ferry operations could merge.",
            "Eastline operates seasonal ferry terminals.",
        ],
        False,
        "A conditional proposition is not proof of ownership.",
        [claim("Northline owns Eastline.", 0), claim(1, 1)],
    ),
]


def pairs():
    for s in samples:
        yield {**s, "key": "public_" + s["key"]}
        q = s["question"]
        title = (
            "Passenger guides"
            if "Alder" in q
            else "Amber Harbor"
            if "Harbor" in q
            else "Companies"
            if "Northline" in q
            else "Amber Ferry"
        )
        yield {
            **s,
            "key": "site_" + s["key"],
            "mode": "website",
            "steps": 4,
            "title": title,
            "plain": True,
            **({"extract": [0]} if "Northline" in q else {}),
        }


async def exercise(data, *args):
    return await (website if data["mode"] == "website" else research)(data, *args)


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in pairs() if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
    )
