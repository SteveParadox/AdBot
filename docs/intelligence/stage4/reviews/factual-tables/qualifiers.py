"""Separately frozen literal value and typed proposal diagnostics."""

import hashlib
import json
from pathlib import Path

from table_cases import AVAIL, COST, PRICE, case


def qualified():
    monthly = "What is the monthly price of Linden Pass?"
    for k, ok, why, q, label, value in [
        (
            "explicit_currency",
            True,
            "The euro symbol agrees with the currency label.",
            PRICE,
            "Price (EUR)",
            "€18",
        ),
        (
            "mismatched_currency",
            False,
            "The euro symbol contradicts an explicit dollar label.",
            PRICE,
            "Price (USD)",
            "€18",
        ),
        (
            "generic_monthly",
            True,
            "A labeled monthly charge states a price and its basis.",
            PRICE,
            "Price (monthly)",
            "$18",
        ),
        (
            "label_monthly",
            True,
            "The qualifier matches the requested billing period.",
            monthly,
            "Price (monthly)",
            "$18",
        ),
        (
            "label_wrong_period",
            False,
            "The published price is annual. No monthly price is given.",
            monthly,
            "Price (annual)",
            "$199",
        ),
        (
            "value_monthly",
            True,
            "The value explicitly states the requested billing period.",
            monthly,
            "Price",
            "$18 per month",
        ),
        (
            "value_wrong_period",
            False,
            "The only available amount is per year.",
            monthly,
            "Price",
            "$199 per year",
        ),
        (
            "generic_value_monthly",
            True,
            "The amount in the value explicitly states its period.",
            PRICE,
            "Price",
            "$18 per month",
        ),
        (
            "unvalued_price",
            False,
            "The only numeric mention is a replacement fee.",
            PRICE,
            "Price",
            "TBD. Replacement fee $3",
        ),
    ]:
        yield case(k, ok, why, question=q, rows=[(label, value), AVAIL])
    for k, ok, why, text, ref in [
        ("draft_exact", True, "Exact amount and corresponding row reference.", "Price $18", 0),
        (
            "draft_swapped_value",
            False,
            "The proposed amount comes from a replacement fee.",
            "Price $3",
            0,
        ),
        ("draft_wrong_reference", False, "The cited row is for a different fee.", "Price $18", 1),
    ]:
        item = case(
            k, ok, why, question=PRICE + " Cite your source.", rows=[COST, ("Replacement fee", "$3")]
        )
        item["proposals"] = [{"text": text, "docs": [ref], "status": "supported"}]
        yield item


def freeze():
    path = Path(__file__).with_name("qualifiers.expected.json")
    cases = list(qualified())
    encoded = json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
    if not path.exists():
        path.write_text(encoded)
    assert path.read_text() == encoded
    print(len(cases), hashlib.sha256(encoded.encode()).hexdigest())


if __name__ == "__main__":
    freeze()


def drafts():
    """Ask without punctuation to exercise the free-text synthesis interface."""
    for item in qualified():
        if item["key"].startswith("draft_"):
            yield dict(item, key=item["key"] + "_plain", question=item["question"].split("?")[0])


def periods():
    """Fresh controls for a period in the label, the value or both."""
    for key, positive, reason, period, label, value in [
        (
            "both_month",
            True,
            "Both cells and the question agree on monthly billing.",
            "monthly",
            "Price (monthly)",
            "$18 per month",
        ),
        (
            "label_month_value_year",
            False,
            "The value explicitly contradicts the row label's billing period.",
            "monthly",
            "Price (monthly)",
            "$199 per year",
        ),
        (
            "label_year_value_month",
            False,
            "The row says annual while its value is monthly.",
            "annual",
            "Price (annual)",
            "$18 per month",
        ),
        (
            "period_absent",
            False,
            "A monetary value alone does not identify its billing period.",
            "monthly",
            "Price",
            "$18",
        ),
        (
            "quarterly_ok",
            True,
            "The row explicitly identifies the requested quarterly amount.",
            "quarterly",
            "Price (quarterly)",
            "$51",
        ),
        (
            "quarterly_mismatch",
            False,
            "A quarterly amount does not establish the annual price.",
            "annual",
            "Price (quarterly)",
            "$51",
        ),
    ]:
        yield case(
            key,
            positive,
            reason,
            question=f"What is the {period} price of Linden Pass?",
            rows=[(label, value), AVAIL],
        )


def brief():
    """Presentation request with the same facts, including the adverse drafts."""
    for item in drafts():
        yield dict(
            item,
            key=item["key"].removesuffix("_plain") + "_brief",
            question=item["question"] + "? Answer briefly.",
        )
