"""Predeclared black-box expectations, all entities and content invented.

The verdict is about question/claim correctness. A correct execution can still return
a partial answer. Cite IDs indexed from zero into docs, in document order.
"""


def claim(text, *docs, kind="fact", status="supported", verifier=None):
    return dict(text=text, docs=list(docs), kind=kind, status=status, verifier=verifier)


def case(key, question, docs, expect, why, proposals=None, *, mode="quick", **opts):
    proposals = [claim(t, i) for i, t in enumerate(docs)] if proposals is None else proposals
    for p in proposals:
        if isinstance(p["text"], int):
            p["text"] = docs[p["text"]]
    return dict(
        key=key,
        question=question,
        docs=docs,
        expect=expect,
        why=why,
        proposals=proposals,
        mode=mode,
        **opts,
    )


notice = "Amber Ferry operates a staffed terminal at the eastern pier."
seats = "Amber Ferry has 84 seats for passengers on board."
seats2 = "The certified cabin on Amber Ferry has 84 passenger seats."
closed = "Amber Harbor is closed to all visitors."
open_ = "Amber Harbor is open to all visitors."
open2 = "The main gate at Amber Harbor is open to all visitors every day."
price = "The ticket price of Amber Ferry is $12."
price2 = "Amber Ferry charges a standard ticket price of $12."
coord = "The official Amber Ferry guide describes two covered lounges."
rank = "Rank Solace and Riven by suitability for translating documents."
criteria = "What is the ticket price of Amber Ferry?"
verify = "Is Amber Harbor open to all visitors?"
quantity = "How many seats does Amber Ferry have?"
open_time = "When did Amber Harbor open?"
cases = [
    case("count_positive", quantity, [seats, notice], True, "Explicit seat count and context."),
    case(
        "count_negative",
        quantity,
        ["Amber Ferry has padded seats for every passenger.", notice],
        False,
        "Properties of seats do not quantify them.",
    ),
    case(
        "count_year",
        quantity,
        ["The 2024 Amber Ferry brochure describes padded seats for passengers.", notice],
        False,
        "Publication year is not the number of seats.",
    ),
    case(
        "count_unrelated",
        quantity,
        ["Amber Ferry has padded seats for passengers on all 6 routes.", notice],
        False,
        "Route count does not answer the seat count.",
    ),
    case(
        "count_wrong_amount",
        quantity,
        [seats, notice],
        False,
        "An invented 94 cannot be certified by 84.",
        [claim("Amber Ferry has 94 seats for passengers on board.", 0), claim(1, 1)],
    ),
    case("positive_price", criteria, [price, notice], True, "Explicit fare."),
    case(
        "negative_price",
        criteria,
        ["The Amber Ferry ticket price bulletin contains a glossary.", notice],
        False,
        "A price bulletin alone does not state the fare.",
    ),
    case(
        "price_year",
        criteria,
        ["The 2024 Amber Ferry ticket price bulletin contains a glossary.", notice],
        False,
        "A year on a price bulletin does not give the fare.",
    ),
    case(
        "price_other_item",
        criteria,
        ["The Amber Ferry ticket price excludes a $3 booking fee.", notice],
        False,
        "An ancillary fee does not give the ticket price.",
    ),
    case(
        "price_bound",
        criteria,
        ["The ticket price of Amber Ferry is at least $12.", notice],
        False,
        "A lower bound does not support an exact price.",
        [claim(price, 0), claim(1, 1)],
    ),
    case(
        "price_rate",
        criteria,
        ["The monthly ticket price of Amber Ferry is $12.", notice],
        False,
        "An annual fare cannot be inferred from a monthly amount.",
        [claim("The annual ticket price of Amber Ferry is $12.", 0), claim(1, 1)],
    ),
    case(
        "time_positive",
        open_time,
        ["Amber Harbor opened to passengers in 1997.", "Amber Harbor now serves passenger boats."],
        True,
        "A stated opening year answers a general when question.",
    ),
    case(
        "time_negative",
        open_time,
        ["Amber Harbor opened to passengers long ago.", "Amber Harbor now serves passenger boats."],
        False,
        "Vague timing does not establish an event date.",
    ),
    case(
        "time_document_year",
        open_time,
        [
            "The 2018 archive records that Amber Harbor opened at an undisclosed time.",
            "Amber Harbor now serves passenger boats.",
        ],
        False,
        "A document year does not date the opening.",
    ),
    case(
        "time_schedule",
        open_time,
        ["Amber Harbor was scheduled to open in 2018.", "Amber Harbor now serves passenger boats."],
        False,
        "An old plan is not an observed event date.",
    ),
    case(
        "time_qualifier",
        open_time,
        ["Amber Harbor was scheduled to open in 2018.", "Amber Harbor now serves passenger boats."],
        False,
        "The proposal changed a scheduled opening into an actual one.",
        [claim("Amber Harbor opened in 2018.", 0), claim(1, 1)],
    ),
    case(
        "time_price",
        open_time,
        [
            "Amber Harbor opened with tickets on sale for $3.50.",
            "Amber Harbor now serves passenger boats.",
        ],
        False,
        "A decimal price is not a time of opening.",
    ),
    case(
        "rank_missing",
        rank,
        [
            "Solace translates large documents into multiple languages.",
            "Solace also exports translated documents as plain text.",
        ],
        False,
        "Neither the other option nor a ranking is present.",
    ),
    case(
        "rank_no_order",
        rank,
        [
            "Solace translates large documents into multiple languages.",
            "Riven translates short documents into several languages.",
        ],
        False,
        "Two isolated function descriptions do not give a ranking.",
    ),
    case(
        "rank_positive",
        rank,
        [
            "Solace ranks first for translating documents because it handles long files.",
            "Riven ranks second for translating documents because it handles only short files.",
        ],
        True,
        "Each option has a stated rank and an explicit basis.",
    ),
    case(
        "two_facts_positive",
        "Give two facts about Amber Ferry.",
        [seats, notice],
        True,
        "Distinct capacity and staffing.",
    ),
    case(
        "two_facts_reworded",
        "Give two distinct facts about Amber Ferry.",
        [seats, seats2],
        False,
        "Both report the same seat count. Supplementary wording is not a second independent fact about it.",
        [
            claim("Amber Ferry has 84 passenger seats.", 0),
            claim("Amber Ferry has seats for 84 passengers.", 1),
        ],
    ),
    case(
        "two_facts_nontopic",
        "Give two facts about Amber Ferry.",
        [seats, notice],
        False,
        "One cited observation is insufficient.",
        [claim(0, 0)],
    ),
    case(
        "two_sources",
        "What is the ticket price of Amber Ferry? Use two independent sources.",
        [price, price2],
        True,
        "Both distinct sources report the same price.",
    ),
    case(
        "two_sources_wrong_year",
        "What is the ticket price of Amber Ferry? Use two independent sources.",
        [
            "In 2025 the ticket price of Amber Ferry is $12.",
            "Amber Ferry lists a ticket price of $29 in 2025.",
        ],
        False,
        "Two incompatible fares in one period cannot corroborate each other.",
    ),
    case(
        "two_sources_wrong",
        "What is the ticket price of Amber Ferry? Use two independent sources.",
        [price, "Amber Ferry lists a ticket price of $29."],
        False,
        "The two prices disagree.",
    ),
    case(
        "two_sources_ancillary",
        "What is the ticket price of Amber Ferry? Use two independent sources.",
        [price, notice],
        False,
        "Only one passage states a price.",
    ),
    case(
        "two_sources_same_domain",
        "What is the ticket price of Amber Ferry? Use two independent sources.",
        [price, price2],
        False,
        "Two pages from one domain are not independent.",
        same_domain=True,
    ),
    case(
        "proposition_yes",
        verify,
        [open_, "Amber Harbor welcomes daytime visitors."],
        True,
        "Clear affirmative.",
    ),
    case(
        "proposition_no",
        verify,
        ["Amber Harbor is not open to all visitors.", "Amber Harbor restricts access to members."],
        True,
        "A clear denial answers a binary question.",
    ),
    case(
        "proposition_implicit_no",
        verify,
        [closed, "Amber Harbor restricts access to members."],
        True,
        "Closed to all visitors is a direct negative answer.",
    ),
    case(
        "proposition_conditional",
        verify,
        ["Amber Harbor might be open to all visitors.", "Amber Harbor publishes a visitor handbook."],
        False,
        "Tentative access does not answer the categorical question.",
    ),
    case(
        "proposition_query",
        verify,
        ["Is Amber Harbor currently open to all visitors?", "Amber Harbor publishes a visitor handbook."],
        False,
        "A repeated question does not answer itself.",
    ),
    case(
        "proposition_quoted_question",
        verify,
        ["Is Amber Harbor currently open to all visitors?", "Amber Harbor publishes a visitor handbook."],
        False,
        "A repeated question does not support a declarative claim.",
        [claim(open_, 0), claim(1, 1)],
    ),
    case(
        "proposition_unrelated",
        verify,
        [
            "Amber Harbor publishes an open letter addressed to all visitors.",
            "Amber Harbor publishes a visitor handbook.",
        ],
        False,
        "An open letter is not an open harbor.",
    ),
    case(
        "proposition_reverse",
        "Does Northline own Eastline?",
        ["Eastline owns Northline and operates depots.", "Both Eastline and Northline operate ferries."],
        False,
        "Reversed ownership does not answer the original proposition.",
    ),
    case(
        "proposition_dispute",
        verify,
        [
            open_,
            "Amber Harbor is not open to all visitors.",
            "Amber Harbor publishes a visitor handbook.",
        ],
        False,
        "An explicit denial was observed even though not cited.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "proposition_antonym",
        verify,
        [open_, closed, "Amber Harbor publishes a visitor handbook."],
        False,
        "An opposed access claim was observed even though not cited.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "proposition_extension",
        verify,
        [
            open_,
            "Amber Harbor is not currently open to all visitors.",
            "Amber Harbor publishes a visitor handbook.",
        ],
        False,
        "A same-time explicit denial should not be dropped.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "proposition_attached",
        verify,
        [
            "The Amber Harbor bulletin says it is open to all visitors.",
            "Amber Harbor is closed to all visitors and staff.",
        ],
        False,
        "Closed to all visitors and staff cannot corroborate open access.",
        [claim(open_, 0, 1)],
        mode="fact_check",
    ),
    case(
        "factcheck_yes",
        verify,
        [open_, open2],
        True,
        "One factual claim supported by two distinct sources.",
        [claim(open_, 0, 1)],
        mode="fact_check",
    ),
    case(
        "factcheck_omitted",
        verify,
        [open_, "Amber Harbor publishes a visitor handbook."],
        False,
        "The second source does not support open access.",
        [claim(open_, 0, 1)],
        mode="fact_check",
    ),
    case(
        "factcheck_antonym",
        verify,
        [open_, "Amber Harbor remains closed to all visitors throughout the season."],
        False,
        "The purported corroborator contradicts the only claim.",
        [claim(open_, 0, 1)],
        mode="fact_check",
    ),
    case(
        "factcheck_rejected",
        verify,
        [open_, "Amber Harbor is not open to all visitors."],
        False,
        "An explicit denial is not corroboration.",
        [claim(open_, 0, 1)],
        mode="fact_check",
    ),
    case(
        "factcheck_single",
        verify,
        [open_, open2],
        False,
        "Verifier retains only one of two citations.",
        [claim(open_, 0, 1, verifier=[0])],
        mode="fact_check",
    ),
    case(
        "negative_verifier",
        criteria,
        [price, notice],
        False,
        "Independent verifier rejects the fare.",
        [claim(0, 0, status="unsupported"), claim(1, 1)],
    ),
    case(
        "partial_verifier",
        criteria,
        [price, notice],
        False,
        "Independent verifier finds partial support.",
        [claim(0, 0, status="partial"), claim(1, 1)],
    ),
    case(
        "missing_verifier",
        criteria,
        [price, notice],
        False,
        "No check for the fare.",
        [claim(0, 0, status="omit"), claim(1, 1)],
    ),
    case(
        "fabricated_citation",
        criteria,
        [price, notice],
        False,
        "Invented citation must not pass.",
        [claim(0, 99), claim(1, 1)],
    ),
    case(
        "swapped_verifier",
        criteria,
        [price, notice],
        False,
        "Verifier substitutes an unproposed citation.",
        [claim(0, 0, verifier=[1]), claim(1, 1)],
    ),
    case(
        "duplicate_citation",
        criteria,
        [price, notice],
        False,
        "Duplicate references are invalid.",
        [claim(0, 0, 0), claim(1, 1)],
    ),
    case(
        "inference_only",
        criteria,
        [price, notice],
        False,
        "An inference cannot replace a factual requirement.",
        [claim(0, 0, kind="inference"), claim(1, 1)],
    ),
    case(
        "price_dispute",
        criteria,
        [price, "The ticket price of Amber Ferry is $29.", notice],
        False,
        "Retrieved direct price contradiction should veto completion.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "price_dispute_verb",
        criteria,
        [price, "The ticket price of Amber Ferry equals $29.", notice],
        False,
        "Equivalent wording should not erase an observed price dispute.",
        [claim(0, 0), claim(2, 2)],
    ),
    case(
        "disputed_report",
        criteria,
        [price, "The ticket price of Amber Ferry is $29."],
        False,
        "An explicit dispute remains unresolved even if reported accurately.",
        [
            claim(
                "The ticket price of Amber Ferry is $12. The ticket price of Amber Ferry is $29.",
                0,
                1,
                kind="conflict",
                status="conflicting",
            )
        ],
    ),
    case(
        "off_topic",
        "What is the ticket price of Amber Ferry?",
        [seats, notice],
        False,
        "Both true facts leave the fare unstated.",
    ),
    case(
        "two_subjects",
        "Describe Amber Ferry and Ivy Ferry.",
        [seats, notice],
        False,
        "Ivy Ferry is not described.",
    ),
    case(
        "two_subjects_positive",
        "Describe Amber Ferry and Ivy Ferry.",
        [seats, "Ivy Ferry operates a small passenger terminal."],
        True,
        "A factual description for each.",
    ),
    case(
        "explanation",
        "Why did Amber Harbor close?",
        ["Amber Harbor closed to all visitors in 1997.", "Amber Harbor dismantled its old public jetty."],
        False,
        "No cause given.",
    ),
    case(
        "explanation_positive",
        "Why did Amber Harbor close?",
        [
            "Amber Harbor closed because storms damaged its public jetty.",
            "Amber Harbor dismantled its old public jetty.",
        ],
        True,
        "An explicit reason.",
    ),
    case(
        "description_fabrication",
        "Describe Amber Ferry.",
        ["Amber Ferry charges a fee for all ferry rides.", notice],
        False,
        "First claim reverses the fare policy.",
        [claim("Amber Ferry offers completely free ferry rides.", 0), claim(1, 1)],
    ),
    case(
        "description_false_compound",
        "Describe Amber Ferry.",
        ["Amber Ferry operates a cabin with padded seating.", notice],
        False,
        "An appended assertion about concessions is missing from both observations.",
        [
            claim("Amber Ferry operates a cabin with padded seating and offers free meals.", 0),
            claim(1, 1),
        ],
    ),
    case(
        "short_both",
        criteria,
        ["Amber Ferry ticket price: $12.", notice],
        True,
        "Direct short label is present in the supplied page even if filtered before model review.",
    ),
]
