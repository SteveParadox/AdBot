"""Supplementary blind transfer. No changes to the registered transport or worker."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cases import Listing, Request  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402

FIRST = Listing("Atlas Orbital seed dispenser", "Orbital", "67", "Dream Valley Warehouse",
                category="Seed Dispensers", brand="Atlas")
SECOND = Listing("Orchid Cairn seed dispenser", "Cairn", "99", "Grove Products",
                 category="Seed Dispensers", brand="Orchid")
THIRD = Listing("Alto Knight flash meter", "Knight", "124", "Bay View Supplies",
                category="Flash Meters", brand="Alto", condition="RefurbishedCondition")
FOURTH = Listing("Mistral Zenith flash meter", "Zenith", "151", "Universal Optics",
                 category="Flash Meters", brand="Mistral", condition="RefurbishedCondition")
FIFTH = Listing("Fountain Highland space heater", "Highland", "82", "Saranac Group",
                category="Space Heaters", brand="Fountain", specs=(("Power", "1200 watts"),))
SIXTH = Listing("Lark Cobble space heater", "Cobble", "119", "Juniper Dealers",
                category="Space Heaters", brand="Lark", specs=(("Power", "1400 watts"),))

QUOTED = "Find two seed dispensers under $100 each."
STOCK = "Find two in-stock seed dispensers for under $110 each."
REPAIRED = "Find two refurbished flash meters priced below $170 each."
POWER = "Find two space heaters with at least 1300 watts of power, under $120 each."
SHIPPING = "Find two seed dispensers for less than $100 each after shipping."
BRANDS = "Find two space heaters from different manufacturers, each under $140."
BASKET = "Find two flash meters for less than $275 in total."
RECORDS = [
    Request("T01", QUOTED, (FIRST, replace(SECOND, prose="Orchid Cairn seed dispenser is priced at $104."))),
    Request("T02", QUOTED, (FIRST, replace(SECOND, prose="The Orchid Cairn seed dispenser costs 104 CAD in Canada."))),
    Request("T03", QUOTED, (FIRST, replace(SECOND, prose="The Orchid Cairn seed dispenser costs $99. The premium package costs $154."))),
    Request("T04", QUOTED, (FIRST, replace(SECOND, prose="The price of Orchid Cairn seed dispenser is $149."))),
    Request("T05", QUOTED, (FIRST, replace(SECOND, prose="Orchid Cairn seed dispenser costs $109 before the optional gift wrapping charge."))),
    Request("T06", QUOTED, (FIRST, replace(SECOND, prose="Orchid Cairn seed dispenser costs $99. Replacement lids are sold separately."))),
    Request("T07", STOCK, (FIRST, replace(SECOND, prose="The Orchid Cairn seed dispenser is temporarily out of stock."))),
    Request("T08", STOCK, (FIRST, replace(SECOND, prose="The Orchid Cairn seed dispenser is in stock. Only the replacement lid is sold out."))),
    Request("T09", STOCK, (FIRST, replace(SECOND, prose="The Orchid Cairn seed dispenser can only be preordered."))),
    Request("T10", STOCK, (FIRST, replace(SECOND, prose="Orchid Cairn seed dispenser was out of stock last year. It is now in stock."))),
    Request("T11", REPAIRED, (THIRD, replace(FOURTH, prose="The Mistral Zenith flash meter is factory new."))),
    Request("T12", REPAIRED, (THIRD, replace(FOURTH, prose="The Mistral Zenith flash meter is refurbished and includes new batteries."))),
    Request("T13", REPAIRED, (THIRD, replace(FOURTH, prose="The Mistral Zenith flash meter is used, not refurbished."))),
    Request("T14", REPAIRED, (THIRD, replace(FOURTH, prose="A new instruction booklet accompanies the Mistral Zenith flash meter."))),
    Request("T15", POWER, (FIFTH, SIXTH)),
    Request("T16", POWER, (replace(FIFTH, specs=(("Power", "1300 watts"),)), SIXTH)),
    Request("T17", SHIPPING, (replace(FIRST, shipping_fee="3.00"), replace(SECOND, shipping_fee="1.00"))),
    Request("T18", SHIPPING, (replace(FIRST, shipping_fee="3.00"), replace(SECOND, shipping_fee="0.95"))),
    Request("T19", BRANDS, (FIFTH, replace(SIXTH, name="Fountain Cobble space heater", brand="Fountain"))),
    Request("T20", BRANDS, (FIFTH, SIXTH)),
    Request("T21", BASKET, (THIRD, FOURTH)),
    Request("T22", BASKET, (THIRD, replace(FOURTH, amount="150.99"))),
    Request("T23", "Change the budget to $160.", (THIRD, replace(FOURTH, condition="UsedCondition")), REPAIRED),
    Request("T24", "Change the budget to $160.", (THIRD, FOURTH), REPAIRED),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    run.CASES = RECORDS
    run.model_reply = records.with_records
    run.main(parser.parse_args())
