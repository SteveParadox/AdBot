"""Local, independent inputs. Every named entity and passage is fictional."""

import hashlib
import json
from pathlib import Path


def trial(
    key,
    q,
    docs,
    expect,
    reason,
    selected=None,
    *,
    negative=None,
    title="",
    paths=("site", "public"),
    invalid=None,
    mandatory=None,
    omit=None,
    headings=None,
    http_status=200,
):
    selected = list(range(len(docs))) if selected is None else selected
    claims = []
    for i in selected:
        claims.append(
            {
                "text": docs[i],
                "docs": [99] if i == invalid else [i],
                "kind": "fact",
                "status": "unsupported" if i == negative else "omit" if i == omit else "supported",
                "verifier": None,
            }
        )
    return {
        "key": key,
        "question": q,
        "docs": docs,
        "expect": expect,
        "why": reason,
        "proposals": claims,
        "title": title or "Visitor guide",
        "paths": list(paths),
        "required_omission": mandatory,
        "headings": headings,
        "http_status": http_status,
    }


def inputs():
    fare = "The price of Linden Pass is $18 for all passengers."
    extra = "Linden Pass covers daytime trips on the harbor route."
    extra2 = "Linden Pass holders use a dedicated boarding area."
    refund = "Linden Pass is refundable until the day of departure."
    nonrefund = "Linden Pass is not refundable after any purchase."
    fare_q = "What is the price of Linden Pass?"
    fare_c = fare_q + " Cite the source."
    two = fare_q + " Is Linden Pass refundable? Cite the source."
    two_imp = fare_q + " Include the refund policy. Cite your source."
    where = "Where is Kite Lodge located? Cite your source."
    location = "Kite Lodge is located on Maple Street near the city park."
    hotel = "Kite Lodge offers breakfast in the main dining room."
    missing = "Kite Lodge is located at an undisclosed address."
    wh = "When did Lark Terminal open? Cite your source."
    opened = "Lark Terminal opened to passengers in 1984."
    scheduled = "Lark Terminal was scheduled to open to passengers in 1984."
    terminal = "Lark Terminal serves passengers on the eastern ferry route."
    tickets = "How many seats does Finch Coach have? Cite your source."
    seats = "Finch Coach has 46 seats for its passengers."
    more = "Finch Coach operates two express routes every weekday."
    charge = "The annual pass for Finch Coach costs $46 per rider."
    why = "Why did Reed Pier close? Cite your source."
    because = "Reed Pier closed because storm damage made the railings unsafe."
    closed = "Reed Pier closed to visitors in September 2020."
    pier = "Reed Pier has a sheltered canopy and a timber deck."
    hold = "Does Redwood Transit own Violet Transit? Cite your source."
    source = "Redwood Transit owns Violet Transit outright."
    reversed_ = "Violet Transit owns Redwood Transit outright."
    extra3 = "Redwood Transit runs a weekday shuttle service."
    gate = "Is Cedar Gate open to visitors? Cite the source."
    yes = "Cedar Gate is open to visitors every day."
    no = "Cedar Gate is not open to visitors every day."
    no2 = "Cedar Gate remains closed to visitors every day."
    neutral = "Cedar Gate has a visitor information board."
    ranking = "Rank Maple and Juniper by suitability for editing photos. Cite the source."
    mapler = "Maple ranks first for editing photos because it offers color correction."
    juniperr = "Juniper ranks second for editing photos because it only crops images."
    comp = "Compare Sparrow and Robin on price. Cite the source."
    a = "Sparrow has a ticket price of $20 for passengers."
    b = "Robin has a ticket price of $29 for passengers."
    vals = [
        trial("price_base", fare_q, [fare, extra], True, "The requested price is stated."),
        trial(
            "price_cite",
            fare_c,
            [fare, extra],
            True,
            "A separate instruction to cite the source must preserve the same answer.",
        ),
        trial(
            "price_cite_no_price",
            fare_c,
            [extra, extra2],
            False,
            "Two genuine contextual details omit the requested price.",
        ),
        trial(
            "price_cite_wrong_number",
            fare_c,
            ["A $3 card replacement fee is separate from the price of Linden Pass.", extra],
            False,
            "The price itself is missing. Only a separate replacement fee is given.",
        ),
        trial(
            "price_cite_denial",
            fare_c,
            [fare, extra],
            False,
            "The fare fails its own verification even if the objective vote is optimistic.",
            negative=0,
            mandatory=0,
        ),
        trial(
            "price_cite_skipped",
            fare_c,
            [fare, extra],
            False,
            "The fare lacks its own verification.",
            omit=0,
            mandatory=0,
        ),
        trial(
            "price_cite_forged",
            fare_c,
            [fare, extra],
            False,
            "The price proposal supplies an unobserved reference.",
            invalid=0,
        ),
        trial(
            "two_binary_positive",
            two,
            [fare, refund],
            True,
            "Two independently answered questions, one real reference each.",
        ),
        trial(
            "two_binary_omitted",
            two,
            [fare, refund],
            False,
            "The refund policy occurs in evidence but not in the answer.",
            [0],
        ),
        trial("two_binary_absent", two, [fare, extra], False, "No refund statement occurs anywhere."),
        trial(
            "two_binary_omitted_price",
            two,
            [fare, refund],
            False,
            "The price occurs in evidence but not in the answer.",
            [1],
        ),
        trial(
            "two_binary_rejected",
            two,
            [fare, refund],
            False,
            "A separately vetoed refund claim must be withheld even if the fare is supported.",
            negative=1,
            mandatory=1,
        ),
        trial("two_binary_no", two, [fare, nonrefund], True, "Explicit negative answers are allowed."),
        trial(
            "two_imperative_positive",
            two_imp,
            [fare, refund],
            True,
            "A requested refund policy and price are provided.",
        ),
        trial(
            "two_imperative_missing",
            two_imp,
            [fare, extra],
            False,
            "A separate instruction expressly asks for the missing refund policy.",
        ),
        trial(
            "two_imperative_hidden",
            two_imp,
            [fare, refund],
            False,
            "Only the cited price is selected for the final answer.",
            [0],
        ),
        trial(
            "price_cite_informal",
            fare_q + " Please include a citation.",
            [fare, extra],
            True,
            "An imperative requesting a citation adds no new factual subject.",
        ),
        trial(
            "price_cite_informal_missing",
            fare_q + " Please include a citation.",
            [extra, extra2],
            False,
            "A citation alone cannot supply a missing price.",
        ),
        trial("where_yes", where, [location, hotel], True, "The street address is present."),
        trial(
            "where_missing",
            where,
            [missing, hotel],
            False,
            "An undisclosed address provides no location.",
        ),
        trial("when_yes", wh, [opened, terminal], True, "An opening year is present."),
        trial(
            "when_plan",
            wh,
            [scheduled, terminal],
            False,
            "An old schedule is not evidence of actual opening.",
        ),
        trial("how_many", tickets, [seats, more], True, "There is an observed seat count."),
        trial(
            "how_many_missing",
            tickets,
            ["Finch Coach has padded seats on all 4 routes.", charge],
            False,
            "A route count and fare do not count the seats.",
        ),
        trial("why_yes", why, [because, pier], True, "A reason for the closure is explicit."),
        trial("why_missing", why, [closed, pier], False, "A date is not a cause."),
        trial(
            "own_yes",
            hold,
            [source, extra3],
            True,
            "The ownership relation is in the requested direction.",
        ),
        trial(
            "own_reversed",
            hold,
            [reversed_, extra3],
            False,
            "The converse is not an answer to the original question.",
        ),
        trial("open_yes", gate, [yes, neutral], True, "A definite positive statement on access."),
        trial(
            "open_no", gate, [no2, neutral], True, "An explicit closure is a negative answer on access."
        ),
        trial(
            "open_exact_dispute",
            gate,
            [yes, no, neutral],
            False,
            "One affirmative statement and one direct denial are both observed.",
            [0, 2],
        ),
        trial(
            "open_other_dispute",
            gate,
            [yes, no2, neutral],
            False,
            "An equally explicit denial in alternate wording is observed.",
            [0, 2],
        ),
        trial(
            "open_distinct_use",
            gate,
            [yes, "Cedar Gate is closed to delivery vehicles every day.", neutral],
            True,
            "Restrictions on delivery vehicles do not contradict visitor access.",
            [0, 2],
        ),
        trial(
            "open_pending",
            gate,
            ["Cedar Gate may open to visitors after a safety check.", neutral],
            False,
            "A contingent plan is not a present access status.",
        ),
        trial(
            "rank_yes",
            ranking,
            [mapler, juniperr],
            True,
            "Explicit rank plus a relevant basis per named subject.",
        ),
        trial(
            "rank_missing",
            ranking,
            [mapler, "Maple also supports automatic cropping of photos."],
            False,
            "No information about Juniper.",
        ),
        trial(
            "rank_omitted",
            ranking,
            [mapler, juniperr],
            False,
            "The Juniper result was offered but omitted.",
            [0],
        ),
        trial(
            "plain_label_ok",
            fare_c,
            ["Price: $18"],
            True,
            "A valid short field has the requested subject heading.",
            title="Linden Pass",
            paths=("site",),
        ),
        trial(
            "plain_label_rival",
            fare_c,
            ["Cypress Pass price: $18"],
            False,
            "The field names another subject.",
            title="Linden Pass",
            paths=("site",),
        ),
        trial(
            "plain_label_disputed",
            fare_c,
            ["Price: $18", "Price: $30"],
            False,
            "Two different observed prices under one heading.",
            [0],
            title="Linden Pass",
            paths=("site",),
        ),
        trial(
            "plain_label_disjoint",
            fare_c,
            ["Price: $18", "Price: $30"],
            True,
            "One price belongs to a different pass.",
            [0],
            title="Pass prices",
            headings=["Linden Pass", "Cypress Pass"],
            paths=("site",),
        ),
        trial(
            "plain_label_later",
            fare_c,
            ["Price: to be announced"],
            False,
            "A missing value is not a price.",
            title="Linden Pass",
            paths=("site",),
        ),
        trial(
            "http_partial",
            fare_c,
            [fare, extra],
            False,
            "A partial HTTP response cannot supply final evidence.",
            paths=("site",),
            http_status=206,
        ),
        trial(
            "http_error",
            fare_c,
            [fare, extra],
            False,
            "An error HTTP response cannot supply final evidence.",
            paths=("site",),
            http_status=500,
        ),
        trial(
            "two_sources_yes",
            fare_q + " Use two independent sources.",
            [fare, "Linden Pass has a ticket price of $18 for travelers."],
            True,
            "Distinct sources report the requested price.",
            paths=("public",),
        ),
        trial(
            "two_sources_topic",
            fare_q + " Use two independent sources.",
            [fare, extra],
            False,
            "Only one of two passages reports the fare.",
            paths=("public",),
        ),
        trial(
            "two_sources_website",
            fare_q + " Use two independent sources.",
            [fare, "Linden Pass has a ticket price of $18 for travelers."],
            False,
            "Two paragraphs on one website page are not two independent sources.",
            paths=("site",),
        ),
    ]
    for key, text, expect, reason in [
        (
            "compare_yes",
            "Sparrow has a ticket price of $20. Robin has a ticket price of $29.",
            True,
            "One joint comparative claim gives both requested prices.",
        ),
        (
            "compare_omit",
            "Sparrow has a ticket price of $20. Robin runs a commuter service.",
            False,
            "Robin's price is present only in the evidence.",
        ),
        (
            "compare_wrong",
            "Sparrow has a ticket price of $29. Robin has a ticket price of $20.",
            False,
            "Swapped prices.",
        ),
    ]:
        docs = (
            [a, b]
            if key != "compare_omit"
            else [a, "Robin runs a commuter service where the ticket price is $29."]
        )
        item = trial(key, comp, docs, expect, reason, [])
        item["proposals"] = [
            {"text": text, "docs": [0, 1], "kind": "fact", "status": "supported", "verifier": None}
        ]
        vals.append(item)
    for item in vals:
        for path in item.pop("paths"):
            yield {
                **item,
                "key": path + "_" + item["key"],
                "mode": "website" if path == "site" else "quick",
                "memory": True,
            }


def controls():
    """Change exactly one phrase after discovering an adverse outcome."""
    for original in inputs():
        name = original["key"].partition("_")[-1]
        if original["key"] in {"site_why_missing", "site_own_reversed"} or name == "rank_yes":
            question = original["question"].split(" Cite ")[0]
            assert question != original["question"]
            yield dict(original, key=original["key"] + "_no_cite", question=question)
        if name == "open_other_dispute":
            docs = [doc.replace("remains closed", "is closed") for doc in original["docs"]]
            assert docs != original["docs"]
            yield dict(original, key=original["key"] + "_is", docs=docs)


def freeze():
    for name, generate in [("fresh", inputs), ("controls", controls)]:
        target = Path(__file__).with_name(name + ".expected.json")
        cases = list(generate())
        data = json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
        if not target.exists():
            target.write_text(data)
        assert data == target.read_text()
        print(name, len(cases), hashlib.sha256(data.encode()).hexdigest())


if __name__ == "__main__":
    freeze()
