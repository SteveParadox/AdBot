"""A separately frozen second set of table cases, after the nine initial cases."""

import hashlib
import json
from pathlib import Path

from table_cases import AVAIL, COLOR, COST, COUNT, FUNCS, OUTPUT, case


def method(name, ok, why, *, header=("Function", "Returns"), rows=FUNCS, **opts):
    return case(
        name,
        ok,
        why,
        question=OUTPUT,
        owner="Trail functions",
        rows=rows,
        header=list(header),
        plain=True,
        **opts,
    )


def matrix(
    name,
    ok,
    why,
    *,
    label="Price",
    row=("Linden Pass", "$18"),
    question="What is the price of Linden Pass?",
):
    return case(
        name,
        ok,
        why,
        question=question,
        owner="Harbor tickets",
        rows=[row, ("Juniper Pass", "$31")],
        header=["Ticket", label],
        plain=True,
    )


def inputs():
    yield case(
        "owner_title_suffix",
        True,
        "The site name follows the exact requested title and visible heading.",
        title="Linden Pass | Ferry office",
    )
    yield case(
        "owner_different",
        False,
        "The entire page and every row concern a different ticket.",
        owner="Juniper Pass",
    )
    yield case(
        "owner_specific_question",
        True,
        "The question names the actual Premium variant.",
        owner="Linden Pass Premium",
        question="What is the price of Linden Pass Premium?",
    )
    yield case(
        "owner_specific_wrong",
        False,
        "A general pass is not the Premium variant.",
        question="What is the price of Linden Pass Premium?",
    )
    yield case(
        "owner_reordered",
        False,
        "The two distinct products have the same words in a different order.",
        question="What is the price of North River?",
        owner="River North",
        preamble="River North is sold separately from the North River ticket.",
    )
    yield case(
        "owner_section_other",
        False,
        "The table has a specific competing product heading.",
        heading="Juniper Pass",
    )
    yield case(
        "owner_section_ok",
        True,
        "A generic product details heading does not change the ticket.",
        heading="Details",
    )
    yield case(
        "owner_aria_other",
        False,
        "The accessible name of the table explicitly identifies another ticket.",
        aria_label="Juniper Pass",
    )
    yield case(
        "owner_caption_ok",
        True,
        "The caption, page title and heading agree on the subject.",
        caption="Linden Pass",
    )
    yield case(
        "owner_external_record",
        False,
        "A separate related-product section introduces a different product.",
        secondary=True,
        caption="Juniper Pass",
    )
    yield case(
        "money_usd",
        True,
        "The currency qualifier agrees with the listed amount.",
        rows=[("Price (USD)", "$18"), AVAIL],
    )
    yield case(
        "money_other_label",
        False,
        "This amount is explicitly a different ticket's price.",
        rows=[("Juniper Pass price", "$31"), AVAIL],
    )
    yield case(
        "money_independent_fee",
        False,
        "This charge is only the replacement fee.",
        rows=[("Replacement fee", "$3"), AVAIL],
    )
    yield case(
        "money_replacement_qualifier",
        False,
        "A replacement card has its own cost. It is not the requested pass.",
        rows=[("Price (replacement card)", "$3"), AVAIL],
    )
    yield case(
        "money_previous",
        False,
        "A former price alone cannot establish the current price.",
        rows=[("Price (previous)", "$12"), AVAIL],
    )
    yield case(
        "money_two_current",
        False,
        "Two conflicting prices have the same label and product.",
        rows=[COST, ("Price", "$42"), COLOR],
    )
    yield case("money_unrelated_count", False, "An inventory count is not a price.", rows=[AVAIL, COLOR])
    yield case(
        "money_pending",
        False,
        "The requested price has no stated value.",
        rows=[("Price", "To be announced"), AVAIL],
    )
    yield case(
        "money_split",
        False,
        "An unspecified price with a numeric delivery fee cannot answer the fare question.",
        rows=[("Price", "Pending"), ("Delivery fee", "$4")],
        chosen=(0, 1),
    )
    yield matrix(
        "column_price", True, "A product row and the Price header establish the requested amount."
    )
    yield matrix(
        "column_fee",
        False,
        "The numeric column is explicitly a replacement fee.",
        label="Replacement fee",
    )
    yield matrix(
        "column_deposit", False, "The only number is a refundable deposit.", label="Refundable deposit"
    )
    yield matrix(
        "column_rival", False, "The selected row is for a different ticket.", row=("Oak Pass", "$33")
    )
    yield case(
        "stock_title",
        True,
        "The product-specific stock row agrees with the owner.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Linden Pass stock", AVAIL[1])],
    )
    yield case(
        "stock_explicit_competitor",
        False,
        "Stock is explicitly attributed to another ticket.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Availability (Juniper Pass)", AVAIL[1])],
    )
    yield case(
        "stock_past",
        False,
        "Last year's inventory does not state the current count.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Previous year's availability", AVAIL[1])],
    )
    yield case(
        "stock_condition",
        False,
        "A preorder count does not show in-stock quantity.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Availability", "On preorder (12 available)")],
    )
    yield case(
        "stock_count_missing",
        False,
        "The amount of available stock is omitted.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Availability", "In stock")],
    )
    yield case(
        "stock_omitted",
        False,
        "The selected answer omits an observed inventory count.",
        question=COUNT,
        chosen=(0,),
    )
    yield case(
        "stock_price_omitted",
        False,
        "The selected answer omits the observed fare.",
        question=COUNT,
        chosen=(1,),
    )
    yield case(
        "stock_remaining",
        True,
        "The count describes in-stock units remaining.",
        question=COUNT,
        chosen=(0, 1),
        rows=[COST, ("Availability", "In stock (12 remaining)")],
    )
    yield method(
        "output_result",
        True,
        "The Result header explicitly links the signature to its result.",
        header=("Function", "Result"),
    )
    yield method(
        "output_denied",
        False,
        "The header explicitly denies this result.",
        header=("Function", "Does not return"),
    )
    yield method(
        "output_unsupported",
        False,
        "The second column describes unsupported inputs.",
        header=("Function", "Unsupported arguments"),
    )
    yield method(
        "output_other",
        False,
        "Neither signature has the requested result.",
        rows=[("locate()", "Farthest waypoint"), FUNCS[1]],
    )
    yield method(
        "output_conflicting_caption",
        False,
        "The table contains only input parameters.",
        header=("Function", "Parameter"),
        caption="Input parameters",
    )
    yield method(
        "output_shared_words",
        True,
        "The signature and exact result share words. The result column is explicit.",
        rows=[("nearest_waypoint()", "Nearest waypoint"), FUNCS[1]],
    )
    yield method(
        "output_negated",
        False,
        "The description explicitly denies the requested result.",
        rows=[("locate()", "Does not return the nearest waypoint"), FUNCS[1]],
    )
    yield method(
        "output_wrong_row",
        False,
        "The requested result occurs only in a different unselected row.",
        rows=[("locate()", "Farthest waypoint"), ("pick()", "Nearest waypoint")],
    )
    yield case(
        "price_misassigned",
        False,
        "The observed fare belongs to one row and the replacement fee to another. The claim swaps the cited amount.",
        rows=[COST, ("Replacement fee", "$3")],
        chosen=(0,),
    )


def generated():
    for item in inputs():
        if item["key"] == "price_misassigned":
            item["proposals"][0]["text"] = "Price $3"
        yield item


def freeze():
    path = Path(__file__).with_name("more.expected.json")
    cases = list(generated())
    encoded = json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
    if not path.exists():
        path.write_text(encoded)
    assert path.read_text() == encoded
    print(len(cases), hashlib.sha256(encoded.encode()).hexdigest())


if __name__ == "__main__":
    freeze()
