"""The same inventory must answer different user constraints without supplier-specific logic."""

import pytest

from app.research.shopping_request import purchase_request
from test_shopping_verification import add, assert_verdict, purchase


@pytest.mark.parametrize("constraint,first,second,count", [
    ("from the Alder brand", "Alder", "Alder", 2),
    ("from the Alder brand", "Alder", "Alder Heat", 1),
    ("manufactured by North River", "North River", "North River", 2),
    ("manufactured by North River", "North River", "", 1),
    ("excluding Alder models", "Alder", "Oak", 1),
    ("excluding Alder models", "Alder Heat", "Oak", 2),
    ("except the Oak brand", "Alder", "Oak", 1),
    ("excluding Oak models", "Alder", "", 1),
    ("from distinct manufacturers", "Alder", "alder.", 1),
    ("from different brands", "Alder", "", 1),
    ("from different brands", "Alder", "Oak", 2),
    ("from two distinct brands", "Alder", "Oak", 2),
    ("from two brands", "Alder", "Alder", 1),
    ("from two brands", "Alder", "Oak", 2),
    ("excluding the manufacturer Oak", "Alder", "Oak", 1),
    ("excluding the brand Oak", "Alder", "Oak", 1),
])
async def test_manufacturer_filters_survive_publication_and_checkpoint(constraint, first, second, count):
    session = purchase(f"Find two fountains {constraint} under €80 each.")
    add(session, 1, brand=first)
    add(session, 2, brand=second, model="T82")
    await assert_verdict(session, count, count == 2)


async def test_brand_and_seller_are_independent_requirements():
    session = purchase("Find two fountains from different brands and different sellers below €80.")
    add(session, 1, brand="Alder", retailer="Market")
    add(session, 2, brand="Oak", retailer="Market", model="T82")
    await assert_verdict(session, 1, False)


@pytest.mark.parametrize("cost", ["under €80 each", "with a combined price below €65"])
@pytest.mark.parametrize("same,count", [(False, 2), (True, 1)])
async def test_joint_brand_and_retailer_assignment_preserves_product_identity(cost, same, count):
    session = purchase(f"Find two fountains from different brands and two different retailers {cost}.")
    gtin = "4006381333931" if same else ""
    for index, (seller, brand, price) in enumerate([
            ("Amber", "Alder", "10"), ("Hazel", "Alder", "45"),
            ("Amber", "Oak", "20"), ("Hazel", "Oak", "30")], 1):
        add(session, index, brand=brand, gtin=gtin, retailer=seller, price=price)
    await assert_verdict(session, count, count == 2)


@pytest.mark.parametrize("clause", ["except products made by Oak", "excluding models from Oak",
                                    "excluding items manufactured by Oak", "not made by Oak"])
async def test_negated_manufacturer_is_not_an_affirmative_filter(clause):
    session = purchase(f"Find two fountains {clause} under €80 each.")
    add(session, 1, brand="Alder")
    add(session, 2, brand="Oak", model="T82")
    await assert_verdict(session, 1, False)
    selected = session.evidence_graph["objective_checks"]["shopping"]["evidence_ids"]
    assert [p["brand"] for p in session.products if p["evidence_id"] in selected] == ["Alder"]


@pytest.mark.parametrize("text,positive,other,expected", [
    ("that each have at least 1,000 lux of illuminance",
     {"Illuminance": "1,200 lux"}, {"Illuminance": "999 lux"}, 1),
    ("that each have at least 1000 lux of illuminance",
     {"Illuminance": "1200 lux"}, {"Illuminance": "1000 lux"}, 2),
    ("that each have at least 1000 lux of illuminance",
     {"Illuminance": "1200 lux"}, {"External rating": "1050 lux"}, 1),
    ("with a volume of at least 24 liters",
     {"Volume": "24 liters"}, {"Volume": "23.99 liters"}, 1),
    ("with a volume of at least 24 liters",
     {"Volume": "24 liters"}, {"Volume": "24 kilograms"}, 1),
    ("with at least 24 liters of volume",
     {"Volume": "24 liters"}, {}, 1),
    ("with at least 24 liters of volume",
     {"Volume": "24 liters"}, {"Volume": "24 to 32 liters"}, 1),
    ("with at least 24 liters of volume",
     {"Volume": "24 liters"}, {"Volume": "25 liters", "volume": "22 liters"}, 1),
    ("with less than 30 watts of power",
     {"Power": "26 watts"}, {"Power": "30 watts"}, 1),
    ("with at most 30 watts of power",
     {"Power": "26 watts"}, {"Power": "30 watts"}, 2),
])
async def test_structured_measurements_bind_to_the_right_property_and_comparator(text, positive, other, expected):
    session = purchase(f"Find two fountains {text} and cost under €80 each.")
    add(session, 1, specifications=positive)
    add(session, 2, model="T82", specifications=other)
    await assert_verdict(session, expected, expected == 2)


@pytest.mark.parametrize("text", [
    "from different brands", "from the Alder brand", "excluding Oak models",
    "with at least 24 liters of volume",
])
def test_follow_up_inventory_scope_keeps_non_price_constraints(text):
    request = purchase_request(f"Find two fountains {text} under €80.")
    assert request.inventory_scope()
    assert purchase_request(request.inventory_scope()) == request
    assert purchase_request("Find two fountains under €80.") != request
