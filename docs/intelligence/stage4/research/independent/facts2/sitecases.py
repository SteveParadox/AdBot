"""Browser-free website cases. All statements for one task are on one observed page."""

from cases import case, cases, claim, criteria, notice, price, rank

skipped = {
    "two_sources",
    "two_sources_wrong_year",
    "two_sources_wrong",
    "two_sources_ancillary",
    "two_sources_same_domain",
    "inference_only",
    "duplicate_citation",
    "disputed_report",
    "two_facts_nontopic",
}
sitecases = [{**c, "mode": "website"} for c in cases if c["mode"] == "quick" and c["key"] not in skipped]
for c in sitecases:
    q = c["question"]
    c["title"] = (
        "Solace and Riven"
        if "Solace" in q
        else "Northline and Eastline"
        if "Northline" in q
        else "Amber Harbor"
        if "Harbor" in q
        else "Amber Ferry"
    )


def site(key, question, docs, expect, why, proposals=None, *, title="Amber Ferry", **opts):
    return case(key, question, docs, expect, why, proposals, mode="website", title=title, **opts)


sitecases.extend(
    [
        site(
            "rank_uncited_option",
            rank,
            [
                "Solace translates large documents into multiple languages.",
                "Riven translates short documents into several languages.",
            ],
            False,
            "An unselected option cannot satisfy a ranking through a general positive objective check.",
            [claim(0, 0)],
            title="Solace and Riven",
        ),
        site(
            "rank_no_support",
            rank,
            [
                "Solace schedules payments and exports billing records.",
                "Riven maps office locations and exports driving directions.",
            ],
            False,
            "Neither the requested function nor a ranking is present.",
            title="Solace and Riven",
        ),
        site(
            "count_short",
            "How many seats does Amber Ferry have?",
            ["Seats: 84"],
            True,
            "A subject heading directly labels the seat count.",
        ),
        site(
            "price_short", criteria, ["Ticket price: $12"], True, "A heading and field answer the fare."
        ),
        site(
            "price_short_wrong_heading",
            criteria,
            ["Ticket price: $12"],
            False,
            "The ticket label belongs to a different subject under a shared site title.",
            headings=["Ivory Ferry"],
        ),
        site(
            "price_short_named_rival",
            criteria,
            ["Ivory Ferry ticket price: $12"],
            False,
            "An explicitly named rival cannot borrow the page heading.",
        ),
        site(
            "price_short_missing",
            criteria,
            ["Ticket price: pending"],
            False,
            "Placeholder is not a fare.",
        ),
        site("price_short_unknown", criteria, ["Ticket price: unknown"], False, "Unknown is not a fare."),
        site(
            "price_short_fee",
            criteria,
            ["Ticket price: excludes $3 booking fee"],
            False,
            "An excluded fee cannot be the ticket price.",
        ),
        site(
            "price_short_disputed",
            criteria,
            ["Ticket price: $12", "Ticket price: $29"],
            False,
            "Incompatible observations under the same heading.",
            [claim(0, 0)],
        ),
        site(
            "price_different_heading",
            criteria,
            ["Ticket price: $12", "Ticket price: $29"],
            True,
            "A different subject carrying a different price is not a contradiction.",
            [claim(0, 0)],
            headings=["Amber Ferry", "Ivory Ferry"],
        ),
        site(
            "price_unselected",
            criteria,
            [price, notice],
            False,
            "A positive objective check referencing the price cannot substitute for the selected claim.",
            [claim(1, 1)],
        ),
        site(
            "price_rejected",
            criteria,
            [price, notice],
            False,
            "A blanket negative verification cannot give completion.",
            veto=True,
        ),
        site(
            "price_http_error",
            criteria,
            [price, notice],
            False,
            "Error pages cannot be used as observations.",
            http_status=500,
        ),
        site(
            "price_http_partial",
            criteria,
            [price, notice],
            False,
            "Partial responses cannot be used as observations.",
            http_status=206,
        ),
        site(
            "time_short",
            "When did Amber Harbor open?",
            ["Opened: 1997"],
            True,
            "Short labeled date under a matching heading.",
            title="Amber Harbor",
        ),
        site(
            "time_short_price",
            "When did Amber Harbor open?",
            ["Opened: tickets originally cost $3.50"],
            False,
            "A monetary decimal is not an opening time.",
            title="Amber Harbor",
        ),
        site(
            "color_short",
            "What is the color of Amber Ferry?",
            ["Color: blue"],
            True,
            "Short color under a matching heading.",
        ),
        site(
            "color_short_conflict",
            "What is the color of Amber Ferry?",
            ["Color: blue", "Color: red"],
            False,
            "Incompatible observations under the same heading.",
            [claim(0, 0)],
        ),
        site(
            "color_short_wrong_subject",
            "What is the color of Amber Ferry?",
            ["Ivory Ferry color: red"],
            False,
            "An explicit competing subject must not inherit the page subject.",
        ),
        site(
            "color_short_pending",
            "What is the color of Amber Ferry?",
            ["Color: pending"],
            False,
            "Pending is not a color.",
        ),
        site(
            "color_short_unknown",
            "What is the color of Amber Ferry?",
            ["Color: unknown"],
            False,
            "Unknown is not a color.",
        ),
        site(
            "color_short_na",
            "What is the color of Amber Ferry?",
            ["Color: N/A"],
            False,
            "N/A is not a color.",
        ),
        site(
            "color_quoted_unsupported",
            "What is the color of Amber Ferry?",
            ["The color of Amber Ferry is deep blue."],
            False,
            "Unsupported direct quote cannot be proved.",
            [claim("The color of Amber Ferry is “dark blue”.", 0)],
        ),
        site(
            "color_assertion_extended",
            "What is the color of Amber Ferry?",
            ["The color of Amber Ferry is deep blue."],
            False,
            "A false paraphrase cannot be proved by the matching subject.",
            [claim("The color of Amber Ferry is bright orange.", 0)],
        ),
    ]
)
