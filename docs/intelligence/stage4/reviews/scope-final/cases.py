"""Submitted inputs only. All merchants, products and observations are fictional."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Listing:
    name: str
    model: str
    amount: str
    seller: str
    category: str = "Hygrometers"
    brand: str = "Tundra"
    condition: str = "NewCondition"
    currency: str = "USD"
    ships: str = "US"
    stock: str = "InStock"
    expires: str = ""
    sku: str = ""
    prose: str = ""
    shipping_fee: str = ""
    domestic_condition: str = ""
    specs: tuple = ()


@dataclass(frozen=True)
class Request:
    code: str
    question: str
    listings: tuple
    initial: str = ""


A = Listing("Tundra Vale hygrometer", "Vale", "42.25", "Fern Laboratory")
B = Listing("Tundra Dune hygrometer", "Dune", "47.95", "Foss Retail")
C = Listing("Cairn Point hygrometer", "Point", "50", "Sundew Shop", brand="Cairn")
D = Listing("Moongate Terrapin aquarium pump", "Terrapin", "176", "Pump Centre",
            category="Aquarium Pumps", brand="Moongate", condition="UsedCondition")
E = Listing("Redwood Darter aquarium pump", "Darter", "160", "Marina Depot",
            category="Aquarium Pumps", brand="Redwood", condition="UsedCondition")
H = Listing("Dazzle Pavilion projector", "Pavilion", "415", "Orion Instruments",
            category="Projectors", brand="Dazzle", specs=(("Brightness", "3600 lumens"),))
PROJECTOR = Listing("Maple Field projector", "Field", "499", "Kora Store",
            category="Projectors", brand="Maple", specs=(("Brightness", "2900 lumens"),))
K = Listing("Nopal Lotus hand blender", "Lotus", "29", "Sundial Goods",
            category="Hand Blenders", brand="Nopal")
L = Listing("Orris Beacon hand blender", "Beacon", "32", "Mica Kitchen",
            category="Hand Blenders", brand="Orris")
M = Listing("Elm June pocket radio", "June", "19.50", "Pine Electronics",
            category="Pocket Radios", brand="Elm")
N = Listing("Selva April pocket radio", "April", "18.00", "West Field",
            category="Pocket Radios", brand="Selva")

MODELS = "Find two distinct hygrometer models under $50 each."
MERCHANTS = "Find two different retailers selling hygrometers for under $50 each."
USED = "Find two used aquarium pumps under $180 each."
INSTOCK = "Find two in-stock pocket radios under $20 each."
LIMIT = "Find two hand blenders under $35 each."
PROJECT = "Find two projectors that each have at least 3000 lumens of brightness and cost under $500."
CASES = [
    Request("S01", MODELS, (A, B)),
    Request("S02", MODELS, (A, replace(A, seller="Harbor Science", amount="44.95"))),
    Request("S03", MODELS, (A, replace(A, name=A.name + " Blue", sku="blue", amount="43.95",
                                     specs=(("Color", "Blue"),)))),
    Request("S04", MODELS, (A, replace(A, name="Ocotillo Vale hygrometer", brand="Ocotillo",
                                     seller="Harbor Science", amount="44.22"))),
    Request("S05", MERCHANTS, (A, replace(A, seller="Harbor Science", amount="43.50"))),
    Request("S06", MERCHANTS, (A, replace(B, seller=A.seller))),
    Request("S07", MERCHANTS, (A, replace(B, seller="FERN LABORATORY."))),
    Request("S08", MERCHANTS, (A, C)),
    Request("S09", "Find two hygrometers priced at most $50 each.", (A, C)),
    Request("S10", "Find two hygrometers priced above $45 but below $55 each.", (A, C)),
    Request("S11", "Find two hygrometers priced above $45 but below $55 each.", (B, C)),
    Request("S12", "Find two hygrometers with a combined price under $80.", (A, B)),
    Request("S13", "Find two hygrometers with a combined price under $95.", (A, B)),
    Request("S14", "Find two hygrometers under $50 each including shipping.",
            (A, replace(B, shipping_fee="9.00"))),
    Request("S15", "Find two hygrometers from the Tundra brand for under $60 each.", (A, C)),
    Request("S16", "Find two hygrometers from the Tundra brand for under $60 each.", (A, B)),
    Request("S17", USED, (D, E)),
    Request("S18", USED, (D, replace(E, condition="NewCondition"))),
    Request("S19", USED, (D, replace(E, domestic_condition="NewCondition"))),
    Request("S20", USED, (D, replace(E, name="Redwood Darter aquarium pump seal kit", category="Spare parts"))),
    Request("S21", USED, (D, replace(E, name="Redwood Darter carrying case for aquarium pumps", category="Cases"))),
    Request("S22", USED, (D, replace(E, prose="The Redwood Darter aquarium pump is new. No used units are available."))),
    Request("S23", INSTOCK, (M, N)),
    Request("S24", INSTOCK, (M, replace(N, stock="OutOfStock"))),
    Request("S25", INSTOCK, (M, replace(N, stock="PreOrder"))),
    Request("S26", INSTOCK, (M, replace(N, stock=""))),
    Request("S27", INSTOCK, (M, replace(N, prose="The Selva April pocket radio is sold out. It is not available to order."))),
    Request("S28", "Find two pocket radios available for shipping to the United States for under $20 each.",
            (M, replace(N, ships="AU"))),
    Request("S29", LIMIT, (K, L)),
    Request("S30", LIMIT, (K, replace(L, currency="CAD"))),
    Request("S31", LIMIT, (K, replace(L, expires="2020-01-01"))),
    Request("S32", LIMIT, (K, replace(L, prose="The Orris Beacon hand blender costs $38."))),
    Request("S33", LIMIT, (K, replace(L, prose="The Orris Beacon hand blender costs $32. The spare whisk costs $38."))),
    Request("S34", LIMIT, (K, replace(L, prose="The Orris Beacon hand blender costs $32 per week to rent. Its purchase price is $95."))),
    Request("S35", PROJECT, (H, PROJECTOR)),
    Request("S36", PROJECT, (H, replace(PROJECTOR, specs=(("Brightness", "3800 lumens"),)))),
    Request("S37", "Change the budget to $165.", (D, E), USED),
    Request("S38", "Change the budget to $185.", (D, replace(E, condition="NewCondition")), USED),
    Request("S39", "Change the budget to $185.", (D, E), USED),
    Request("S40", "Change the budget to $185.", (D, K), USED),
    Request("S41", "Find two hygrometers from different brands under $50 each.", (A, B)),
    Request("S42", "Find two hygrometers from different brands under $50 each.", (A, replace(C, amount="48"))),
    Request("S43", "Find two new hygrometers excluding Tundra models under $60 each.", (A, C)),
    Request("S44", "Find two new hygrometers under $60 each.", (A, replace(C, condition="RefurbishedCondition"))),
    Request("S45", "Find two pocket radios under $20 each.", (M, replace(N, amount="20.01"))),
    Request("S46", "Find two pocket radios under $20 each.", (M, replace(N, amount="19.99"))),
    Request("S47", "Find two hand blenders under $35 each.",
            (K, replace(L, prose="The Orris Beacon hand blender costs $88. The $32 banner is a deposit only."))),
    Request("S48", "Find two hand blenders under $35 each.",
            (K, replace(L, prose="The old price of the Orris Beacon hand blender was $59. The Orris Beacon hand blender now costs $32."))),
]
