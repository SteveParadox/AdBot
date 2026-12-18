"""Matched constraint combinations in the frozen local shopping environment."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cases import Listing, Request  # noqa: E402
import records  # noqa: E402
import run  # noqa: E402


def make(question, category, one, two, **common):
    def item(values):
        identity, model, amount, seller = values
        return Listing(identity, model, amount, seller, brand=identity.split()[0], category=category, **common)

    return question, item(one), item(two)


INV = make("Find two in-stock inverters with at least 800 watts of continuous power under $300 each including shipping.",
           "Inverters", ("Juniper Quartz inverter", "Quartz", "220", "Harbor Electric"),
           ("River Spark inverter", "Spark", "298", "Avenue Solar"), shipping_fee="1.50",
           specs=(("Continuous power", "800 watts"), ("Peak power", "1600 watts")))
SCAN = make("Find two refurbished portable scanners from different brands for under $500 in total.",
            "Portable Scanners", ("Grove Flight portable scanner", "Flight", "284", "Trestle Export"),
            ("Neon Swift portable scanner", "Swift", "215", "Oldcastle Office"),
            condition="RefurbishedCondition")
SCOPE = make("Find two telescopes priced above $90 and below $190 each.", "Telescopes",
             ("Ribbon Ridge telescope", "Ridge", "91", "Solstice Store"),
             ("Pike Orbit telescope", "Orbit", "180", "Lightfield Science"))
PRESS = make("Find two heat presses with a platen width of at least 15 inches under $250 each.",
             "Heat Presses", ("Iron Arc heat press", "Arc", "170", "Metallic Market"),
             ("Cascade Flow heat press", "Flow", "190", "Kettle Makers"),
             specs=(("Platen width", "15 inches"), ("Platen length", "18 inches")))
CAM = make("Find two different sellers offering the same model of laboratory camera for under $400 each.",
           "Laboratory Cameras", ("Daybreak Dawn laboratory camera", "Dawn", "317", "Sierra Components"),
           ("Daybreak Dawn laboratory camera", "Dawn", "376", "Tallgrass Scientific"))
SHIP = make("Find two coffee mills priced at most $60 each with free shipping.", "Coffee Mills",
            ("Reed Bay coffee mill", "Bay", "60", "Lemon Cookware"),
            ("Salix Shore coffee mill", "Shore", "46", "Islet Kitchen"), shipping_fee="0.00")
FOLLOW = make("Find two new field compasses excluding Delta models for under $85 each.", "Field Compasses",
              ("Peak Northerly field compass", "Northerly", "69", "Outdoor Trading"),
              ("Rill Stream field compass", "Stream", "79", "Cabin Outfitters"))
EDIT = "Change the budget to $80."


def case(code, family, *, revision="", **changes):
    query, one, two = family
    return Request(code, revision or query, (one, replace(two, **changes)), query if revision else "")


RECORDS = [
    case("X01", INV),
    case("X02", INV, shipping_fee="2.00"),
    case("X03", INV, specs=(("Continuous power", "700 watts"), ("Peak power", "2000 watts"))),
    case("X04", INV, prose="The River Spark inverter is in stock. Spare cables are unavailable."),
    case("X05", SCAN),
    case("X06", SCAN, amount="216"),
    case("X07", SCAN, brand="Grove", name="Grove Swift portable scanner"),
    case("X08", SCAN, prose="The Neon Swift portable scanner is refurbished instead of new."),
    case("X09", SCAN, prose="The Neon Swift portable scanner is new instead of refurbished."),
    case("X10", SCOPE),
    case("X11", SCOPE, prose="The Pike Orbit telescope costs $87 before applicable sales taxes."),
    case("X12", SCOPE, prose="The Pike Orbit telescope costs $180. The mount costs $87 separately."),
    case("X13", PRESS),
    case("X14", PRESS, specs=(("Platen width", "12 inches"), ("Platen length", "18 inches"))),
    case("X15", PRESS, specs=(("Platen length", "18 inches"),)),
    case("X16", CAM),
    case("X17", CAM, brand="Summit", name="Summit Dawn laboratory camera"),
    case("X18", CAM, seller="SIERRA COMPONENTS."),
    case("X19", SHIP),
    case("X20", SHIP, shipping_fee="0.01"),
    case("X21", FOLLOW, revision=EDIT),
    case("X22", FOLLOW, revision=EDIT, name="Delta Stream field compass", brand="Delta"),
    case("X23", FOLLOW, revision=EDIT, condition="UsedCondition"),
    case("X24", FOLLOW, revision=EDIT, brand="Deltafox", name="Deltafox Stream field compass"),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", nargs="+")
    run.CASES = RECORDS
    run.model_reply = records.with_records
    run.main(parser.parse_args())
