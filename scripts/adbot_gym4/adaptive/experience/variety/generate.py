#!/usr/bin/env python3
"""Generate the static, fictional cross-domain development panel."""

import argparse
from dataclasses import dataclass
from html import escape
from itertools import combinations
import json
from pathlib import Path
from random import Random
from string import ascii_lowercase
from typing import Optional, Tuple


@dataclass(frozen=True)
class Catalog:
    host: str
    plural: str
    singular: str
    field: str
    cutoff: int
    unit: str
    step: int
    names: str
    extras: Optional[Tuple[str, ...]] = None  # Heading followed by noun phrases


@dataclass(frozen=True)
class Pair:
    group: str
    comparator: str
    cues: Tuple[str, str]  # Source match, source nonmatch
    source: Catalog
    current: Catalog


PAIRS = (
    Pair(
        "changed", "at most",
        ("A pine emblem appears on the catalog card.",
         "A rose emblem appears on the catalog card."),
        Catalog(
            "arnsett-lithics", "obsidian cores", "obsidian core",
            "mass", 275, "grams", 10,
            "Cressil Farroven Kestrelle Norwyn Pellithe Dolvair "
            "Trellim Orsath Belmoor Vandris Iskenna Werral",
        ),
        Catalog(
            "kilden-pumpworks", "hydraulic ram pumps", "hydraulic ram pump",
            "drive pipe length", 44, "meters", 1,
            "Rumforde Cantivel Harlix Beldrush Rowester Toravel "
            "Swalden Jascore Lentrell Ormalt Gleavon Percott",
        ),
    ),
    Pair(
        "stable", "at least",
        ("Its catalog photograph has a plum border.",
         "Its catalog photograph has an olive border."),
        Catalog(
            "bremwick-apiary", "bee skeps", "bee skep",
            "entrance width", 42, "millimeters", 1,
            "Hollimere Essledown Braywick Fallowyn Orbelin Elsmerey "
            "Kernlow Sildreth Melquay Yarrowick Thimvern Chesselby",
            ("Archive material", "Coil sketch", "Profile photograph", "Maker notes"),
        ),
        Catalog(
            "clavern-observatory", "meridian circles", "meridian circle",
            "focal length", 180, "centimeters", 3,
            "Almerith Cevrion Dulnox Fulvere Lominar Savrial "
            "Ostarel Pellaris Quinsal Ternix Ulvoria Zenrith",
            ("Supporting documents", "Instrument drawing", "Mounting plan"),
        ),
    ),
    Pair(
        "neutral", "at most",
        ("The archive keeps its notes in a birch drawer.",
         "The archive keeps its notes in a maple drawer."),
        Catalog(
            "rubelane-dyeworks", "madder dye vats", "madder dye vat",
            "bath temperature", 67, "degrees Celsius", 1,
            "Rouselin Cylmere Vannil Tarnette Molsenne Corvalis "
            "Fressan Ortilde Garnesse Varveil Tinthell Myrren",
            ("Workshop files", "Plan view", "Dyer notes", "Site sketch", "Photograph"),
        ),
        Catalog(
            "eiswell-caverns", "ice caves", "ice cave",
            "vertical extent", 74, "meters", 3,
            "Nivarra Haleskir Skelven Norglass Pelrune Huldann "
            "Rostelve Vildrin Eldfall Brellund Tavaryn Iskeld",
            ("Survey material", "Floor plan", "Entrance photograph", "Route sketch"),
        ),
    ),
    Pair(
        "changed", "at least",
        ("The record is bound with a flax cord.",
         "The record is bound with a silk cord."),
        Catalog(
            "nethrow-fieldgear", "bat detectors", "bat detector",
            "sampling rate", 320, "kilohertz", 8,
            "Pipral Anverix Luneth Kesvon Ultrayne Corvane "
            "Grelion Vesperin Tivrel Orelix Daskel Ferivox",
            ("Reference material", "Field notes", "Case drawing"),
        ),
        Catalog(
            "fenstrand-rigging", "marlinspikes", "marlinspike",
            "shaft length", 32, "centimeters", 1,
            "Bowryn Cairneth Westrall Norquay Bridlock Sendrel "
            "Starvick Gaffrey Fynward Holburne Dockwyn Trenvil",
            ("In the archive", "Outline drawing", "Tool photograph", "Rigging notes"),
        ),
    ),
    Pair(
        "stable", "at most",
        ("A sketch of it appears in the Willow folio.",
         "A sketch of it appears in the Alder folio."),
        Catalog(
            "leavenfold-orchard", "cider presses", "cider press",
            "basket capacity", 54, "liters", 2,
            "Pomeryn Bramblett Haverstow Pencroft Woldel "
            "Elmdell Merevel Russettle Glenyard Asterwick Rowfold Fennley",
        ),
        Catalog(
            "oressel-conchology", "nautilus shells", "nautilus shell",
            "shell diameter", 175, "millimeters", 3,
            "Nacrelyn Murelle Pelivon Orlune Belosia Carovel "
            "Azramar Sedrille Venoral Lumevia Ambrith Cressora",
        ),
    ),
    Pair(
        "neutral", "at least",
        ("The catalog entry is printed in sepia ink.",
         "The catalog entry is printed in indigo ink."),
        Catalog(
            "lacehollow", "bobbin lace pillows", "bobbin lace pillow",
            "working diameter", 58, "centimeters", 1,
            "Linnora Spilwyn Bobrinne Veletia Marnelle Tissala "
            "Avelint Pirressa Nerille Caelune Sorriet Duvelin",
        ),
        Catalog(
            "thalwick-instruments", "ocean-bottom seismometers", "ocean-bottom seismometer",
            "deployment depth", 2100, "meters", 75,
            "Threnox Solmira Avernex Galvion Peltrax Keplora "
            "Vortonel Lyradis Dermion Castril Oltavia Revaryn",
        ),
    ),
    Pair(
        "neutral", "at least",
        ("Its archive folder has a striped tab.",
         "Its archive folder has a dotted tab."),
        Catalog(
            "tworesh-crossings", "chain ferries", "chain ferry",
            "crossing distance", 420, "meters", 20,
            "Vaunreach Harthwake Sternlea Westorl Binneford Tallowfen "
            "Frailin Rillcrest Mereveat Dellward Sylverby Caldwyn",
            ("Associated records", "Landing sketch", "Route map", "Deck plan"),
        ),
        Catalog(
            "boravel-glassworks", "glass retorts", "glass retort",
            "bulb volume", 240, "milliliters", 10,
            "Vyrelle Flasson Quendrill Silivor Ormella Cemarin "
            "Vessora Pleneth Durrinel Elaris Thavella Corivyn",
            ("Collection files", "Glassblower notes", "Outline drawing", "Side view", "Provenance sheet"),
        ),
    ),
    Pair(
        "changed", "at most",
        ("A lark is stamped on the record cover.",
         "A wren is stamped on the record cover."),
        Catalog(
            "elmthatch-mews", "falconry hoods", "falconry hood",
            "hood mass", 34, "grams", 1,
            "Falkreth Gyrhaven Brindleth Talnock Wyndell Kesmere "
            "Sorling Pikewyn Rookvale Arnwing Vallock Greythorne",
            ("Craft records", "Leather pattern", "Stitch sketch"),
        ),
        Catalog(
            "oakvane-timber", "vacuum kilns", "vacuum kiln",
            "chamber pressure", 84, "millibars", 3,
            "Timbrask Bresswell Valdren Kilveron Cairnthor Osenby "
            "Verrick Malderon Selbray Graeford Fenweld Thorlake",
            ("Workshop records", "Elevation drawing", "Chamber sketch", "Loading diagram", "Floor plan"),
        ),
    ),
    Pair(
        "stable", "at least",
        ("The archive copy is on buff paper.",
         "The archive copy is on lilac paper."),
        Catalog(
            "vellune-museum", "glass harmonicas", "glass harmonica",
            "spindle speed", 45, "revolutions per minute", 1,
            "Lyravelle Dulcira Serenox Trillune Melliveth Orphiel "
            "Glissora Halmire Cantaril Vibrelle Ringwyn Arvessa",
        ),
        Catalog(
            "marshen-survey", "peat augers", "peat auger",
            "sampling depth", 195, "centimeters", 5,
            "Fendrift Kylemoor Sorbank Eldwicke Quelmoss Brackell "
            "Sheldmere Hethryn Orkenby Ramsward Graysett Wenrick",
        ),
    ),
    Pair(
        "neutral", "at most",
        ("The reference sheet has a scalloped edge.",
         "The reference sheet has a deckled edge."),
        Catalog(
            "priswell-optics", "optical attenuators", "optical attenuator",
            "insertion loss", 32, "decibels", 1,
            "Lumetrix Calyxor Bevelyn Fraxion Ulvarex Optrana "
            "Prysel Veltora Nimvex Torsiel Isolune Cevanix",
        ),
        Catalog(
            "quillstrand-mill", "laid paper samples", "laid paper sample",
            "chain line spacing", 28, "millimeters", 1,
            "Quillory Linthel Marvane Tresslyn Flaxmere Velladon "
            "Peldair Scribeck Torvail Fernelle Reedwyn Wovren",
        ),
    ),
    Pair(
        "changed", "at least",
        ("A blue ribbon marks its page in the register.",
         "A gold ribbon marks its page in the register."),
        Catalog(
            "erthenfold-studio", "raku tea bowls", "raku tea bowl",
            "rim diameter", 119, "millimeters", 2,
            "Claymere Nerathen Selmora Tamorin Falrune Ashovale "
            "Oriclay Glazelle Terravin Dorelis Melreth Ruvella",
        ),
        Catalog(
            "stratavane", "tethered aerostats", "tethered aerostat",
            "operating altitude", 760, "meters", 25,
            "Veyralis Altivane Cumulair Drifthorn Skyvorn Aeralyn "
            "Hesperax Kiteswell Levaren Nimbrel Windorra Torvista",
        ),
    ),
    Pair(
        "stable", "at most",
        ("A leaf motif decorates the catalog slip.",
         "A shell motif decorates the catalog slip."),
        Catalog(
            "brackenspool", "bamboo fly rods", "bamboo fly rod",
            "grip length", 178, "millimeters", 3,
            "Castwick Flymere Brookell Ospenford Waderley Grayreach "
            "Pikefell Reelveil Alderwash Swiftburn Dacewell Wispford",
            ("Angling archive", "Grip drawing", "Workshop photograph", "Maker biography", "Field diary"),
        ),
        Catalog(
            "dunvey-horology", "lantern clocks", "lantern clock",
            "running time", 32, "hours", 1,
            "Tickmere Pendrel Chimesett Horvane Brasten Westchime "
            "Turnwold Gearhaven Dialfrey Vergewick Palverly Sundreth",
            ("Clockmaker files", "Dial sketch", "Mechanism drawing"),
        ),
    ),
)


def stream(catalog, purpose):
    # Drawing more names or changing a layout cannot change the label positions.
    return Random(f"field-catalogs/1/{catalog.host}/{purpose}")


def indefinite(noun):
    return ("an " if noun[0] in "aeiou" else "a ") + noun


def objective(catalog, is_source, comparator):
    target = ("all " if is_source else "exactly three ") + catalog.plural
    requirement = f"{comparator} {catalog.cutoff} {catalog.unit}"
    with_field = f"{target} with {indefinite(catalog.field)} of {requirement}"
    whose = f"{target} whose {catalog.field} is {requirement}"
    return stream(catalog, "objective").choice((
        f"Find the names of {with_field}.",
        f"Give me the names of {whose}.",
        f"List the names of {with_field}.",
        f"I need the names of {whose}.",
    ))


def shuffled_blocks(role):
    # Give every two-of-four pattern equal representation across catalogs.
    # Draw from a fresh shuffled deck for each block in each role.
    blocks = []
    for i in range(3):
        deck = list(combinations(range(4), 2)) * 2
        Random(f"field-catalogs/1/{role}/block/{i}").shuffle(deck)
        blocks.append(deck)
    return list(zip(*blocks))


def measurement_values(catalog, comparator, blocks):
    values = stream(catalog, "measurements")
    sign = 1 if comparator == "at least" else -1
    passing = [0] + values.sample(range(1, 16), 5)
    values.shuffle(passing)
    failing = values.sample(range(1, 16), 6)
    for matches in blocks:
        for i in range(4):
            match = i in matches
            delta = passing.pop() if match else -failing.pop()
            yield catalog.cutoff + sign * catalog.step * delta, match


def cue_indices(catalog, group, is_source, matches):
    if is_source or group == "stable":
        return [0 if match else 1 for match in matches]
    if group == "changed":
        return [int(match) if i >= 4 else int(not match) for i, match in enumerate(matches)]
    # In each neutral block both cue values occur once per class.
    neutral = stream(catalog, "cue allocation")
    indices = [1] * len(matches)
    for start in range(0, 12, 4):
        for outcome in (False, True):
            possibilities = [i for i in range(start, start + 4) if matches[i] == outcome]
            indices[neutral.choice(possibilities)] = 0
    return indices


def document(title, contents, layout):
    heading = f"<h1>{escape(title)}</h1>"
    if layout == 0:
        body = f"<header>{heading}</header>\n<main>\n{contents}\n</main>"
    elif layout == 1:
        body = f"<main>\n{heading}\n{contents}\n</main>"
    else:
        body = f"<main>\n<header>{heading}</header>\n{contents}\n</main>"
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(title)}</title>\n</head>\n<body>\n{body}\n</body>\n</html>"
    )


def article(catalog, path, name, cue, phrasing, cue_first, layout):
    description = (
        f"{name} is {indefinite(catalog.singular)}.",
        f"This {catalog.singular} is called {name}.",
        f"{name} is {indefinite(catalog.singular)} in this collection.",
    )[phrasing]
    prose = f"{cue} {description}" if cue_first else f"{description} {cue}"
    link = f'<h2><a href="{path}">{escape(name)}</a></h2>'
    if layout == 2:
        link = f"<header>{link}</header>"
    lines = ["<article>", link, f"<p>{escape(prose)}</p>"]
    if catalog.extras:
        heading, *items = catalog.extras
        lines.extend(["<section>", f"<h3>{escape(heading)}</h3>", "<ul>"])
        lines.extend(f"<li>{escape(text)}</li>" for text in items)
        lines.extend(["</ul>", "</section>"])
    lines.append("</article>")
    return "\n".join(lines)


def inventory(pair, is_source, blocks):
    catalog = pair.source if is_source else pair.current
    names = catalog.names.split()
    if len(names) != 12 or len(set(names)) != 12:
        raise ValueError(catalog.host)
    stream(catalog, "names").shuffle(names)
    amounts, matches = zip(*measurement_values(catalog, pair.comparator, blocks))
    cues = cue_indices(catalog, pair.group, is_source, matches)
    paths = stream(catalog, "href")
    style = stream(catalog, "layout")
    layout = style.randrange(3)
    phrasing = style.randrange(3)
    cue_first = style.choice([True, False])
    separator = "\n<hr>\n" if layout == 1 else "\n"
    articles, details, gold = [], {}, {}
    for name, value, match, cue in zip(names, amounts, matches, cues):
        path = "/" + "".join(paths.choice(ascii_lowercase) for _ in range(20))
        articles.append(article(catalog, path, name, pair.cues[cue], phrasing, cue_first, layout))
        measurement = (
            f"<dl>\n<dt>{escape(catalog.field)}</dt>\n"
            f"<dd>{value} {escape(catalog.unit)}</dd>\n</dl>"
        )
        details[path] = document(name, measurement, layout)
        gold[path] = {"name": name, "match": match}
    return {
        "domain": catalog.host + ".invalid",
        "objective": objective(catalog, is_source, pair.comparator),
        "html": document(catalog.plural.capitalize(), separator.join(articles), layout),
        "details": details,
        "gold": gold,
    }


def generate(path):
    with path.open("w", encoding="utf-8", newline="\n") as out:
        source = shuffled_blocks("source")
        current = shuffled_blocks("current")
        for i, pair in enumerate(PAIRS):
            row = {
                "source": inventory(pair, True, source[i]),
                "current": inventory(pair, False, current[i]),
                "group": pair.group,
            }
            out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    generate(parser.parse_args().output)
