"""Write a deterministic set of paired, synthetic read-only catalog cases."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from html import escape
from pathlib import Path


@dataclass(frozen=True)
class Catalog:
    kind: str
    field: str
    unit: str
    threshold: int
    readings: tuple[int, ...]
    variants: tuple[str, str]
    pattern: str
    items: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Pair:
    group: str
    operator: str
    source: Catalog
    current: Catalog


# The two variants describe a visible part of each object. The position of
# that phrase in a sentence and the page layout are independent of the values.
PAIRS = (
    Pair(
        "stable",
        "at least",
        Catalog(
            "loom", "Weaving width", "cm", 70,
            (64, 82, 70, 47, 91, 57, 62, 54, 85, 78, 38, 96),
            ("an ash frame", "a maple frame"),
            "BAABABBBAABA",
            (
                ("Fenlow", "a red shuttle"),
                ("Mazren", "brass hinges"),
                ("Brelta", "a striped apron"),
                ("Caswyn", "a fluted knob"),
                ("Yarden", "black treadles"),
                ("Delveri", "a linen tie"),
                ("Gresta", "a carved beam"),
                ("Senvik", "a white cord"),
                ("Tessari", "a steel ratchet"),
                ("Orneth", "a green heddle bar"),
                ("Lurven", "a notched shuttle"),
                ("Penril", "a round crank"),
            ),
        ),
        Catalog(
            "lantern", "Burn time", "h", 8,
            (11, 7, 4, 16, 6, 10, 8, 3, 9, 5, 14, 2),
            ("a ribbed globe", "a frosted globe"),
            "BAABABBABABA",
            (
                ("Qorla", "a wire bail"),
                ("Isver", "a copper cap"),
                ("Talorin", "a blue base"),
                ("Horren", "a brass wick wheel"),
                ("Vedra", "a clasp on the side"),
                ("Petwin", "a red hood"),
                ("Ollira", "a curved hook"),
                ("Bandri", "a leather grip"),
                ("Revelo", "a knurled ring"),
                ("Wessom", "a wooden handle"),
                ("Lathen", "a mesh guard"),
                ("Jubria", "a square foot"),
            ),
        ),
    ),
    Pair(
        "stable",
        "at most",
        Catalog(
            "tripod", "Folded length", "mm", 580,
            (520, 575, 624, 603, 712, 580, 445, 697, 560, 680, 615, 470),
            ("lever locks", "twist locks"),
            "BBAAABBABAAB",
            (
                ("Doriva", "a rubber collar"),
                ("Reffel", "a canvas strap"),
                ("Ashnel", "a silver clamp"),
                ("Zormin", "a bubble level"),
                ("Mondera", "a blue mounting plate"),
                ("Halvio", "spiked feet"),
                ("Ildri", "a ball head"),
                ("Ulmaro", "a foam sleeve"),
                ("Kirsen", "a yellow release tab"),
                ("Vennek", "a metal hook"),
                ("Belor", "a pan handle"),
                ("Gulven", "a hexagonal knob"),
            ),
        ),
        Catalog(
            "cabinet", "Mass", "kg", 46,
            (54, 59, 46, 32, 42, 37, 66, 53, 61, 44, 39, 68),
            ("paneled doors", "louvered doors"),
            "BBAAAABBBAAB",
            (
                ("Lovari", "ceramic pulls"),
                ("Frevon", "a marble top"),
                ("Nellor", "a painted cornice"),
                ("Basri", "iron hinges"),
                ("Paluna", "a recessed base"),
                ("Wandra", "brass knobs"),
                ("Gryton", "a cherry veneer"),
                ("Veldo", "turned legs"),
                ("Tanora", "a glass shelf"),
                ("Zinley", "a walnut trim"),
                ("Etsera", "a raised lip"),
                ("Odrin", "a tiled surface"),
            ),
        ),
    ),
    Pair(
        "stable",
        "at least",
        Catalog(
            "mixer", "Motor power", "W", 340,
            (375, 250, 420, 300, 280, 510, 200, 340, 450, 235, 315, 600),
            ("a blue dial", "a white dial"),
            "ABABBABAABBA",
            (
                ("Jalini", "a steel bowl"),
                ("Mordel", "a splash guard"),
                ("Fassio", "a swivel head"),
                ("Zelna", "an orange cord"),
                ("Rontha", "a black housing"),
                ("Dailor", "a wire whisk"),
                ("Orlune", "a tilt lever"),
                ("Kervin", "a glass bowl"),
                ("Cindra", "a rubber mat"),
                ("Yelko", "a dough hook"),
                ("Vilmor", "a silver stripe"),
                ("Pethil", "a curved stand"),
            ),
        ),
        Catalog(
            "rope", "Breaking force", "N", 8200,
            (6600, 10400, 7300, 8600, 8200, 13300, 7100, 5800, 11700, 9400, 5200, 7800),
            ("a striped sheath", "a checkered sheath"),
            "BABAAABBAABB",
            (
                ("Samelk", "a black sleeve"),
                ("Jorvi", "a spliced eye"),
                ("Ulenza", "a green tip"),
                ("Pathel", "a white binding"),
                ("Bramis", "a stitched loop"),
                ("Dorsen", "a metal thimble"),
                ("Ivrin", "a red tracer"),
                ("Hurnel", "a yellow whip finish"),
                ("Londri", "a rubber end cap"),
                ("Norria", "a purple thread"),
                ("Ostero", "a woven eye"),
                ("Wasken", "a blue ferrule"),
            ),
        ),
    ),
    Pair(
        "stable",
        "at most",
        Catalog(
            "teapot", "Capacity", "ml", 860,
            (915, 720, 750, 950, 860, 1050, 1240, 605, 980, 520, 1120, 780),
            ("a straight spout", "a curved spout"),
            "ABBABAABABAB",
            (
                ("Nivaro", "a bamboo handle"),
                ("Tamra", "a jade glaze"),
                ("Bensol", "a copper rim"),
                ("Fedia", "a floral motif"),
                ("Ulissa", "a domed lid"),
                ("Junvek", "a speckled finish"),
                ("Drielle", "a loop handle"),
                ("Yalton", "a silver finial"),
                ("Emvik", "a flared foot"),
                ("Sorlyn", "a cobalt band"),
                ("Calura", "a square lid"),
                ("Mortenna", "a painted crane"),
            ),
        ),
        Catalog(
            "paddle", "Weight", "g", 760,
            (710, 825, 790, 685, 950, 875, 720, 760, 695, 805, 680, 830),
            ("a rounded blade", "a square blade"),
            "BAABAABBBABA",
            (
                ("Hestron", "a cork grip"),
                ("Quantae", "a red shaft"),
                ("Zavrel", "a leather wrap"),
                ("Fynla", "a black tip"),
                ("Ithran", "a cedar handle"),
                ("Kessol", "a brass collar"),
                ("Drayvi", "a green stripe"),
                ("Nelwin", "a rubber ring"),
                ("Varlen", "a striped grip"),
                ("Povira", "a painted wave"),
                ("Gasven", "a white edge"),
                ("Emrail", "a tapered shaft"),
            ),
        ),
    ),
    Pair(
        "changed",
        "at least",
        Catalog(
            "pump", "Pressure", "kPa", 120,
            (124, 117, 142, 112, 120, 98, 145, 166, 91, 93, 108, 138),
            ("a wooden handle", "a plastic handle"),
            "ABABABBBAAAB",
            (
                ("Andril", "a brass nozzle"),
                ("Marnis", "a flat base"),
                ("Grellon", "a gray barrel"),
                ("Osevin", "a striped hose"),
                ("Hailor", "a round gauge"),
                ("Vereli", "a blue valve"),
                ("Lendri", "a hexagonal fitting"),
                ("Jentho", "a coiled tube"),
                ("Caldin", "a polished stem"),
                ("Peryn", "a green cap"),
                ("Wollis", "a ribbed footplate"),
                ("Sorvik", "a chrome lever"),
            ),
        ),
        Catalog(
            "kite", "Line length", "m", 35,
            (28, 42, 36, 30, 25, 60, 16, 50, 19, 45, 35, 32),
            ("a ribbon tail", "a fringed tail"),
            "ABBAABBABAAB",
            (
                ("Lyskel", "a yellow sail"),
                ("Hovren", "a star design"),
                ("Bivona", "a bamboo spar"),
                ("Densil", "a blue nose"),
                ("Irven", "a spotted panel"),
                ("Torill", "a red border"),
                ("Amesko", "a diamond outline"),
                ("Mertha", "a silver keel"),
                ("Zevion", "a striped wing"),
                ("Corunae", "a white bridle"),
                ("Revlin", "a spiral print"),
                ("Pariso", "a purple patch"),
            ),
        ),
    ),
    Pair(
        "changed",
        "at most",
        Catalog(
            "clock", "Sound level", "dB", 38,
            (43, 49, 31, 36, 42, 27, 23, 53, 38, 41, 29, 61),
            ("a square face", "a round face"),
            "BBAABABABABA",
            (
                ("Jovena", "a brass bezel"),
                ("Nortelva", "Roman numerals"),
                ("Zelmin", "a swinging pendulum"),
                ("Wesrin", "a blue minute hand"),
                ("Perril", "a slate case"),
                ("Alveta", "a walnut frame"),
                ("Gilsan", "a crystal cover"),
                ("Firal", "a red second hand"),
                ("Cirlea", "a painted sun"),
                ("Hovella", "gold markers"),
                ("Ulsten", "a black dial"),
                ("Dorren", "a silver bell"),
            ),
        ),
        Catalog(
            "scanner", "Scan time", "s", 24,
            (18, 22, 27, 36, 24, 31, 16, 28, 34, 32, 20, 19),
            ("a sliding lid", "a hinged lid"),
            "BBAABAABBBAA",
            (
                ("Weskar", "a white bezel"),
                ("Lemral", "a document tray"),
                ("Jastin", "a blue switch"),
                ("Zerwen", "a glass platen"),
                ("Gandor", "a green lamp"),
                ("Hashil", "a silver shell"),
                ("Bariel", "an angled display"),
                ("Erunna", "a recessed handle"),
                ("Plavon", "a gray cable"),
                ("Orleta", "a black border"),
                ("Tunric", "a side vent"),
                ("Vothel", "a raised button"),
            ),
        ),
    ),
    Pair(
        "null",
        "at least",
        Catalog(
            "bench", "Seat height", "in", 18,
            (19, 17, 13, 21, 20, 14, 12, 18, 15, 22, 16, 23),
            ("a slatted back", "a solid back"),
            "ABABAABBABBA",
            (
                ("Brinva", "a green cushion"),
                ("Sudren", "a carved crest"),
                ("Emorra", "a tiled seat"),
                ("Jorin", "a walnut rail"),
                ("Loressa", "a blue armrest"),
                ("Mirelo", "a cast iron base"),
                ("Gremwil", "a pine seat"),
                ("Zevan", "an arched stretcher"),
                ("Tollin", "tapered legs"),
                ("Nesari", "a white finish"),
                ("Peltonna", "fluted posts"),
                ("Harvic", "a painted vine"),
            ),
        ),
        Catalog(
            "drum", "Tuning frequency", "Hz", 210,
            (175, 265, 190, 224, 195, 182, 243, 210, 271, 142, 235, 145),
            ("chrome hoops", "black hoops"),
            "BAABBABAABBA",
            (
                ("Cervan", "a maple shell"),
                ("Maliri", "a felt damper"),
                ("Gessan", "a white head"),
                ("Frynel", "a copper badge"),
                ("Palmeri", "a red wrap"),
                ("Essaro", "a satin finish"),
                ("Dawnil", "a mesh head"),
                ("Welva", "a carrying strap"),
                ("Hyrven", "brass lugs"),
                ("Tulsen", "a blue shell"),
                ("Izaren", "a marbled pattern"),
                ("Quorin", "a metal stand"),
            ),
        ),
    ),
    Pair(
        "null",
        "at most",
        Catalog(
            "fan", "Speed", "rpm", 970,
            (980, 890, 970, 1100, 760, 940, 1080, 1320, 1010, 880, 650, 1210),
            ("a circular guard", "a square guard"),
            "BBAAABABABAB",
            (
                ("Talvik", "a pedestal base"),
                ("Vidori", "a white switch"),
                ("Kinsor", "a copper hub"),
                ("Armino", "a pull cord"),
                ("Yuleth", "a recessed dial"),
                ("Rulven", "a gray motor cover"),
                ("Delora", "a chrome stand"),
                ("Bevron", "a black handle"),
                ("Quenna", "a red button"),
                ("Mersil", "a blue blade"),
                ("Haleno", "a wooden foot"),
                ("Fenrik", "a silver rim"),
            ),
        ),
        Catalog(
            "grill", "Preheat time", "min", 17,
            (12, 24, 15, 19, 29, 14, 16, 20, 17, 22, 13, 28),
            ("a ribbed grate", "a flat plate"),
            "AABBABABBAAB",
            (
                ("Balori", "a brass thermometer"),
                ("Nevrin", "a wooden shelf"),
                ("Corvil", "a domed cover"),
                ("Heroda", "a red handle"),
                ("Salven", "a steel stand"),
                ("Yuvori", "a gray drip tray"),
                ("Trillem", "a black hinge"),
                ("Jarnel", "a ceramic insert"),
                ("Meriso", "a green lid"),
                ("Fellor", "a chrome rack"),
                ("Wistal", "a round vent"),
                ("Orvini", "a copper trim"),
            ),
        ),
    ),
)


@dataclass(frozen=True)
class Layout:
    container: str
    span: int
    banner: str
    heading: str
    paragraph: str
    summary_first: bool = False


# Each pair of templates is in source, current order.
LAYOUTS = (
    (Layout("section", 4, "", "header", ""), Layout("table", 3, "header", "", "div")),
    (Layout("ul", 6, "header", "div", ""), Layout("div", 3, "", "", "div", True)),
    (Layout("table", 2, "div", "", ""), Layout("ul", 4, "", "header", "div")),
    (Layout("div", 12, "", "div", "div", True), Layout("table", 4, "header", "", "")),
    (Layout("ul", 3, "div", "", "div"), Layout("section", 6, "", "header", "")),
    (Layout("table", 3, "", "header", "div"), Layout("ul", 12, "div", "", "", True)),
    (Layout("section", 3, "header", "div", "", True), Layout("table", 2, "", "", "div")),
    (Layout("ul", 4, "", "", ""), Layout("div", 6, "header", "header", "div")),
)


def wrap(tag: str, body: str) -> str:
    return f"<{tag}>{body}</{tag}>" if tag else body


def render_index(category: str, cards: list[str], layout: Layout) -> str:
    heading = wrap(layout.banner, wrap("h1", escape(category.capitalize())))
    blocks = []
    for offset in range(0, len(cards), layout.span):
        chunk = cards[offset:offset + layout.span]
        if layout.container == "table":
            blocks.append(wrap("tr", "".join(wrap("td", card) for card in chunk)))
        elif layout.container == "ul":
            blocks.append(wrap("ul", "".join(wrap("li", card) for card in chunk)))
        else:
            blocks.append(wrap(layout.container, "".join(chunk)))
    body = "".join(blocks)
    if layout.container == "table":
        body = wrap("table", wrap("tbody", body))
    return wrap("main", heading + body)


def render_case(spec: Catalog, operator: str, layout: Layout, count: str) -> dict:
    category = "benches" if spec.kind == "bench" else spec.kind + "s"
    objective = (
        f"List {count} {category} with a {spec.field.lower()} of "
        f"{operator} {spec.threshold} {spec.unit}."
    )
    cards = []
    details = {}
    gold = {}
    bridges = ("with", "featuring", "that has", "that features")
    if not len(spec.items) == len(spec.pattern) == len(spec.readings) == 12:
        raise ValueError(f"Inconsistent catalog size for {category}")
    for (name, feature), variant, value in zip(spec.items, spec.pattern, spec.readings):
        token = hashlib.sha256(("paired-local-v1/" + name).encode()).digest()
        path = "/detail/" + token[:8].hex()
        cluster = spec.variants["AB".index(variant)]
        first, second = (feature, cluster) if token[8] % 2 else (cluster, feature)
        bridge = bridges[token[9] % len(bridges)]
        sentence = f"{name} is a {spec.kind} {bridge} {first} and {second}."
        heading = wrap(layout.heading, f'<h2><a href="{path}">{escape(name)}</a></h2>')
        summary = wrap(layout.paragraph, wrap("p", escape(sentence)))
        contents = summary + heading if layout.summary_first else heading + summary
        cards.append(wrap("article", contents))
        details[path] = (
            f"<main><h1>{escape(name)}</h1>"
            f"<dl><dt>{escape(spec.field)}</dt><dd>{value} {escape(spec.unit)}</dd></dl></main>"
        )
        match = value >= spec.threshold if operator == "at least" else value <= spec.threshold
        gold[path] = {"name": name, "match": match}
    return {
        "domain": category,
        "objective": objective,
        "html": render_index(category, cards, layout),
        "details": details,
        "gold": gold,
    }


def generate(path: Path) -> None:
    if len(PAIRS) != len(LAYOUTS):
        raise ValueError("Missing layout")
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for pair, (before, after) in zip(PAIRS, LAYOUTS):
            record = {
                "source": render_case(pair.source, pair.operator, before, "all"),
                "current": render_case(pair.current, pair.operator, after, "exactly three"),
                "group": pair.group,
            }
            output.write(json.dumps(record, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    generate(parser.parse_args().output)
