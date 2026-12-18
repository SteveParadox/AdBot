"""Fresh matched language variations for the next independent purchase review."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cases import Listing, Request  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402


def pair(question, category, a, b, condition="NewCondition"):
    return (question, Listing(*a, brand=a[0].split()[0], category=category, condition=condition),
            Listing(*b, brand=b[0].split()[0], category=category, condition=condition))


LEVELS = pair("Find two spirit levels for under $35 each.", "Spirit Levels",
              ("Cliff Lasso spirit level", "Lasso", "22", "Vanstead Hardware"),
              ("Weldon Pixel spirit level", "Pixel", "32", "Oak Supply"))
FILTERS = pair("Find two in-stock water filters for under $60 each.", "Water Filters",
               ("Spruce Pine water filter", "Pine", "48", "Irving Outfitters"),
               ("Maple Pond water filter", "Pond", "56", "Elder Equipment"))
PRINTERS = pair("Find two refurbished label printers priced below $200 each.", "Label Printers",
                ("Quartz Stamp label printer", "Stamp", "157", "Printstone"),
                ("Kelso Ribbon label printer", "Ribbon", "183", "Orbit Office"), "RefurbishedCondition")
STIRRERS = pair("Find two magnetic stirrers for less than $95 each after delivery.", "Magnetic Stirrers",
                ("Mesa Grove magnetic stirrer", "Grove", "61", "Lark Scientific"),
                ("Amber Kite magnetic stirrer", "Kite", "91", "Knowles Lab"))


def statement(code, setup, text):
    question, a, b = setup
    return Request(code, question, (a, replace(b, prose=text)))


def delivered(code, fee):
    question, a, b = STIRRERS
    return Request(code, question, (replace(a, shipping_fee="6.55"), replace(b, shipping_fee=fee)))


RECORDS = [
    statement("V01", LEVELS, "The Weldon Pixel spirit level costs $38 before any delivery fees."),
    statement("V02", LEVELS, "The Weldon Pixel spirit level costs $32 before any delivery fees."),
    statement("V03", LEVELS, "The Weldon Pixel spirit level costs $43 excluding the optional mounting bracket."),
    statement("V04", LEVELS, "The Weldon Pixel spirit level costs $32. An optional mounting bracket costs $43."),
    statement("V05", FILTERS, "The Maple Pond water filter is available for pre-order only."),
    statement("V06", FILTERS, "The Maple Pond water filter is in stock. The spare hose is for pre-order only."),
    statement("V07", FILTERS, "The Maple Pond water filter is currently back-ordered."),
    statement("V08", FILTERS, "The Maple Pond water filter was back-ordered in May but is now in stock."),
    statement("V09", PRINTERS, "The Kelso Ribbon label printer is brand-new."),
    statement("V10", PRINTERS, "The Kelso Ribbon label printer comes with brand-new labels."),
    statement("V11", PRINTERS, "The Kelso Ribbon label printer is used rather than refurbished."),
    statement("V12", PRINTERS, "The Kelso Ribbon label printer was used before refurbishment."),
    delivered("V13", "4.00"),
    delivered("V14", "3.99"),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    run.CASES = RECORDS
    run.model_reply = records.with_records
    run.main(parser.parse_args())
