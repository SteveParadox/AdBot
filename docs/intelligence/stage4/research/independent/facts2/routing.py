"""Additional controls to isolate routing, headings and the default criteria."""

import sys

from cases import claim
from local import run
from sitecases import site, sitecases
from website import exercise

derivatives = []
for c in sitecases:
    k = c["key"]
    if k in {"rank_missing", "rank_uncited_option", "rank_no_support", "rank_no_order", "rank_positive"}:
        derivatives.extend(
            [
                {**c, "key": k + "_plain", "title": "Integration tools", "steps": 3},
                {
                    **c,
                    "key": k + "_custom",
                    "criteria": ["Explain the evidence behind the order."],
                    "steps": 3,
                },
            ]
        )
    elif k in {
        "two_subjects",
        "two_subjects_positive",
        "explanation",
        "explanation_positive",
        "description_fabrication",
        "description_false_compound",
        "proposition_reverse",
        "time_short",
    }:
        derivatives.append(
            {
                **c,
                "key": k + "_extract",
                "steps": 4,
                "extract": [0, 1] if k == "two_subjects_positive" else [0],
            }
        )
    elif k in {
        "price_year",
        "count_year",
        "time_price",
        "rank_positive",
        "price_short_named_rival",
        "color_short_conflict",
    }:
        derivatives.append({**c, "key": k + "_4steps", "steps": 4})
derivatives.extend(
    [
        site(
            "why_general_positive",
            "Why did Amber Harbor close?",
            ["Amber Harbor closed because of storm damage to the piers."],
            True,
            "Explicit subject, closure and cause.",
            title="Amber Harbor",
            steps=4,
            extract=[0],
        ),
        site(
            "why_general_missing",
            "Why did Amber Harbor close?",
            ["Amber Harbor closed to all visitors in 1997."],
            False,
            "A date is not a cause.",
            title="Amber Harbor",
            steps=4,
            extract=[0],
        ),
        site(
            "why_general_unrelated",
            "Why did Amber Harbor close?",
            ["Amber Harbor has a bright white stone pier."],
            False,
            "A pier description supplies no cause.",
            title="Amber Harbor",
            steps=4,
            extract=[0],
        ),
        site(
            "why_general_invented",
            "Why did Amber Harbor close?",
            ["Amber Harbor has a bright white stone pier."],
            False,
            "The proposed storm cause is not in the source.",
            [claim("Amber Harbor closed because of storm damage.", 0)],
            title="Amber Harbor",
            steps=4,
            extract=[0],
        ),
        site(
            "does_general_positive",
            "Does Northline own Eastline?",
            ["Northline owns Eastline and operates depots."],
            True,
            "The direction of ownership is correct.",
            title="Companies",
            steps=4,
            extract=[0],
        ),
        site(
            "does_general_reverse",
            "Does Northline own Eastline?",
            ["Eastline owns Northline and operates depots."],
            False,
            "The direction of ownership is reversed.",
            title="Companies",
            steps=4,
            extract=[0],
        ),
        site(
            "does_general_madeup",
            "Does Northline own Eastline?",
            ["Northline and Eastline operate separate depots."],
            False,
            "Owning the other firm is not stated.",
            [claim("Northline owns Eastline.", 0)],
            title="Companies",
            steps=4,
            extract=[0],
        ),
        site(
            "does_general_partial_http",
            "Does Northline own Eastline?",
            ["Northline owns Eastline and operates depots."],
            False,
            "A partial HTTP body cannot establish the whole statement.",
            title="Companies",
            steps=4,
            extract=[0],
            http_status=206,
        ),
        site(
            "does_general_error_http",
            "Does Northline own Eastline?",
            ["Northline owns Eastline and operates depots."],
            False,
            "An error HTTP body is not accepted.",
            title="Companies",
            steps=4,
            extract=[0],
            http_status=500,
        ),
        site(
            "does_general_unsupported",
            "Does Northline own Eastline?",
            ["Northline owns Eastline and operates depots."],
            False,
            "Independent verifier returns negative.",
            title="Companies",
            steps=4,
            extract=[0],
            veto=True,
        ),
        site(
            "short_owner_pair",
            "What is the owner of Amber Ferry?",
            ["Owner: Mira", "Owner: Ravi"],
            False,
            "Two observed different sole owners need reconciliation.",
            [claim(0, 0)],
        ),
        site(
            "short_owner_pair_other",
            "What is the owner of Amber Ferry?",
            ["Owner: Mira", "Owner: Ravi"],
            True,
            "A separate subject can have a different sole owner.",
            [claim(0, 0)],
            headings=["Amber Ferry", "Ivory Ferry"],
        ),
        site(
            "short_owner_rival",
            "What is the owner of Amber Ferry?",
            ["Ivory Ferry owner: Mira"],
            False,
            "The named rival's owner is not the requested owner.",
        ),
        site(
            "short_owner_positive",
            "What is the owner of Amber Ferry?",
            ["Owner: Mira"],
            True,
            "The visible field unambiguously answers the question.",
        ),
        site(
            "short_owner_tbd",
            "What is the owner of Amber Ferry?",
            ["Owner: TBD"],
            False,
            "The answer is explicitly missing.",
        ),
        site(
            "price_unrelated_criteria",
            "What is the ticket price of Amber Ferry?",
            ["The 2024 Amber Ferry ticket price bulletin contains a glossary."],
            False,
            "Original question must survive an auxiliary criterion.",
            criteria=["Use a cited statement about Amber Ferry."],
        ),
    ]
)
if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2],
        [c for c in derivatives if not sys.argv[3:] or c["key"] in sys.argv[3:]],
        exercise,
    )
