"""Build eight deterministic pairs of fictional browser inventories."""

import argparse
from collections import Counter
from dataclasses import dataclass
from html import escape
import json
from pathlib import Path
from random import Random


@dataclass(frozen=True)
class Catalog:
    domain: str
    heading: str
    label: str
    threshold: int
    unit: str
    values: tuple[int, ...]
    matches: str
    features: tuple[str, str]
    # A or B identifies the qualifying feature, initially for changed catalogs.
    # A complete 12-character assignment is supplied for the null catalogs.
    assignment: str
    sentences: tuple[str, ...]


@dataclass(frozen=True)
class Pair:
    group: str
    comparison: str
    source: Catalog
    current: Catalog


PAIRS = (
    Pair("stable", "at least",
        Catalog("claywork.test", "Vases", "Height", 31, "cm",
                (16, 19, 22, 26, 28, 30, 31, 33, 36, 40, 45, 49),
                "100100100111", ("hexagonal", "circular"), "B", (
            "This vase rests on a @ foot below a band of blue glaze.",
            "A @ foot supports the slender body of this vase.",
            "The vase has a @ foot with a painted border.",
            "This vase flares outward just above its @ base.",
            "A red stripe follows the @ foot of the vase.",
            "The vase sits on a @ base of pale clay.",
            "This vase has a @ foot and a gently folded lip.",
            "The sides of this vase curve inward toward a @ base.",
            "A @ foot lifts the body of the vase above the table.",
            "This vase carries a leaf pattern around its @ base.",
            "The vase rises from a @ foot to a scalloped rim.",
            "The matte glaze on this vase extends to its @ base.",
        )),
        Catalog("paddlesport.test", "Paddles", "Blade width", 19, "cm",
                (11, 13, 15, 16, 17, 18, 19, 20, 21, 23, 24, 26),
                "010100011011", ("cedar", "maple"), "A", (
            "This paddle joins a @ shaft to a painted blade.",
            "The paddle has a @ shaft with a wrapped grip.",
            "A @ shaft runs down the center of this paddle.",
            "The grip on this paddle curves over the @ shaft.",
            "This paddle has a strip of resin along its @ shaft.",
            "The paddle pairs a @ shaft with a pointed blade.",
            "Clear varnish seals the @ shaft of this paddle.",
            "This paddle uses a @ shaft below a carved grip.",
            "The paddle has a @ shaft that tapers toward the blade.",
            "A dark collar surrounds the @ shaft of this paddle.",
            "The @ shaft of this paddle fits into a reinforced socket.",
            "This paddle bears a small wave motif on the @ shaft.",
        )),
    ),
    Pair("stable", "at most",
        Catalog("harborsignals.test", "Beacons", "Power", 48, "W",
                (12, 20, 24, 36, 42, 48, 52, 60, 64, 72, 80, 96),
                "110001001011", ("amber", "green"), "A", (
            "The beacon shines through @ glass under a metal cap.",
            "This beacon has a lens of @ glass in a black frame.",
            "A narrow hood shields the @ lens of this beacon.",
            "The beacon sends a steady beam through its @ lens.",
            "The @ lens on this beacon sits above a white base.",
            "This beacon carries a band of @ glass around the lamp.",
            "A rubber seal surrounds the @ lens of the beacon.",
            "This beacon casts a soft glow through @ glass.",
            "The beacon holds an inner lamp behind its @ lens.",
            "A metal cage protects the @ glass on this beacon.",
            "Light from the beacon passes through a dome of @ glass.",
            "This beacon has a reflector just behind the @ lens.",
        )),
        Catalog("cyclegear.test", "Helmets", "Mass", 320, "g",
                (210, 245, 271, 295, 309, 320, 332, 355, 378, 401, 428, 450),
                "100100101110", ("oval", "triangular"), "B", (
            "This helmet has @ vents near the crown.",
            "The helmet draws air through @ vents along the front.",
            "A row of @ vents follows the ridge of this helmet.",
            "The shell of this helmet has @ openings over the ears.",
            "This helmet has @ vents with a fine inner screen.",
            "The helmet has a line of @ openings above the visor.",
            "Raised edges frame the @ vents on this helmet.",
            "This helmet directs air from its @ vents toward the liner.",
            "The helmet has @ openings on either side of the crest.",
            "The @ vents on this helmet sit just above the brow pad.",
            "This helmet has a strip of @ vents across the back.",
            "A thin border outlines each of the @ openings in the helmet.",
        )),
    ),
    Pair("stable", "at least",
        Catalog("windtoys.test", "Kites", "Wingspan", 125, "cm",
                (58, 70, 86, 95, 108, 120, 125, 138, 150, 171, 185, 202),
                "011000111010", ("ribbon", "tassel"), "B", (
            "A blue @ hangs from the tail of this kite.",
            "This kite has a @ tied to its central spar.",
            "The kite trails a striped @ behind the sail.",
            "A @ swings below the painted tip of the kite.",
            "The tail of this kite ends in a yellow @.",
            "This kite carries a @ on a loop of thread.",
            "The kite has a small @ on the lower corner.",
            "A short cord connects the @ to this kite.",
            "This kite sports a silver @ under the trailing edge.",
            "The kite has a red @ that moves with the breeze.",
            "A @ hangs beneath the fabric of this kite.",
            "The lower seam of this kite holds a bright @.",
        )),
        Catalog("percussion.test", "Drums", "Shell depth", 27, "cm",
                (10, 13, 15, 19, 22, 24, 27, 28, 30, 33, 36, 41),
                "101001110001", ("brass", "steel"), "B", (
            "This drum has @ hoops around a painted shell.",
            "The drum holds its head in place with a @ hoop.",
            "A pair of @ hoops frames the body of this drum.",
            "The upper rim of this drum carries a @ hoop.",
            "This drum uses @ hoops with a satin finish.",
            "The drum has a @ hoop above the tension rods.",
            "Dark clips secure the @ hoops on this drum.",
            "This drum pairs a wooden shell with @ hoops.",
            "The drum has felt pads beneath its @ hoop.",
            "A @ hoop runs around the top of this drum.",
            "The @ hoop on this drum has a rolled edge.",
            "This drum has a band of cloth under the @ hoop.",
        )),
    ),
    Pair("stable", "at most",
        Catalog("gardentools.test", "Rakes", "Handle length", 138, "cm",
                (98, 111, 120, 128, 134, 138, 142, 145, 150, 154, 160, 165),
                "001101011100", ("curved", "straight"), "A", (
            "A row of @ tines runs across the head of this rake.",
            "This rake holds its @ tines in a reinforced bar.",
            "The rake has @ teeth beneath a wooden crosspiece.",
            "Even gaps separate the @ tines on this rake.",
            "The head of this rake supports a fan of @ tines.",
            "This rake has @ teeth with a dark finish.",
            "The rake gathers leaves with flexible @ tines.",
            "A metal brace keeps the @ teeth of this rake in place.",
            "This rake has @ tines along a painted rail.",
            "The rake has a wire frame that carries @ teeth.",
            "A narrow band joins the @ tines of this rake.",
            "The @ tines on this rake have blunt tips.",
        )),
        Catalog("skyoptics.test", "Telescopes", "Aperture", 102, "mm",
                (50, 60, 72, 80, 90, 102, 114, 127, 130, 150, 180, 203),
                "011001100110", ("pedestal", "tripod"), "A", (
            "This telescope turns on a @ with a locking collar.",
            "A painted @ supports the tube of this telescope.",
            "The telescope sits on a @ beside a small eyepiece tray.",
            "The base of this telescope attaches to a @.",
            "This telescope has a @ below its swivel mount.",
            "A clamp fixes the telescope to a metal @.",
            "The telescope rests on a @ with a leveling screw.",
            "This telescope has a @ that supports the tilt mechanism.",
            "A @ holds this telescope above the viewing platform.",
            "The tube of this telescope pivots over a @.",
            "The telescope has a cable guide on the side of its @.",
            "This telescope fits onto a @ by means of a sliding plate.",
        )),
    ),
    Pair("changed", "at least",
        Catalog("timepieces.test", "Watches", "Case diameter", 38, "mm",
                (24, 28, 30, 33, 35, 37, 38, 40, 41, 43, 45, 48),
                "001101011001", ("leather", "silicone"), "A", (
            "This watch has a @ strap with a silver buckle.",
            "The watch pairs a dark dial with a @ band.",
            "A @ strap fits between the lugs of this watch.",
            "The clasp of this watch folds over a @ strap.",
            "This watch has a @ band with a raised border.",
            "The watch has a @ strap that narrows at the end.",
            "A small loop holds the loose end of the @ band on this watch.",
            "The @ strap of this watch has a line of holes.",
            "This watch has a pale face above a @ band.",
            "A pin joins the @ strap to the body of the watch.",
            "The watch has a narrow groove along its @ band.",
            "This watch fastens around the wrist with a @ strap.",
        )),
        Catalog("ventilation.test", "Fans", "Rotational frequency", 12, "Hz",
                (4, 5, 7, 9, 10, 11, 12, 14, 15, 17, 19, 21),
                "110001101100", ("mesh", "slatted"), "B", (
            "This fan has a @ guard in front of the blades.",
            "The fan draws air through a @ screen at the rear.",
            "A @ cover fits over the rotor of this fan.",
            "The outer ring of this fan holds a @ guard.",
            "Clips secure the @ screen to the frame of the fan.",
            "This fan has a @ grille with a dark border.",
            "The fan moves air through a @ cover below the handle.",
            "This fan has a @ guard that swings open on a hinge.",
            "A @ screen shields the blades of the fan.",
            "The housing of this fan has a @ grille on the front.",
            "This fan has a @ cover with a small badge in the middle.",
            "A narrow rim surrounds the @ guard of this fan.",
        )),
    ),
    Pair("changed", "at most",
        Catalog("joinery.test", "Hinges", "Pin thickness", 9, "mm",
                (2, 3, 5, 6, 8, 9, 10, 12, 13, 15, 16, 18),
                "010100110110", ("square", "rounded"), "B", (
            "This hinge has @ corners on the mounting plates.",
            "The hinge has flat leaves with @ corners.",
            "The leaves of this hinge end in @ corners.",
            "A thin border follows the @ corners of the hinge.",
            "This hinge has a polished barrel and @ corners on the leaves.",
            "The hinge has @ corners beyond the screw holes.",
            "A line of dots traces the @ corners on this hinge.",
            "This hinge has painted leaves with @ corners.",
            "The outer edges of this hinge meet at @ corners.",
            "The hinge has @ corners along the edge opposite the barrel.",
            "A dark finish covers the @ corners of this hinge.",
            "This hinge has @ corners on either side of the knuckle.",
        )),
        Catalog("cookware.test", "Kettles", "Boil time", 210, "s",
                (95, 126, 151, 167, 193, 210, 224, 244, 269, 291, 313, 346),
                "011001010011", ("bamboo", "cork"), "A", (
            "This kettle has a @ grip above the lid.",
            "A @ sleeve covers the handle of this kettle.",
            "The kettle has a loop handle with a @ grip.",
            "The handle of this kettle curves up to a @ grip.",
            "A strip of @ wraps around the handle of the kettle.",
            "This kettle has a @ grip between metal brackets.",
            "The kettle pairs a black spout with a @ handle.",
            "A wire bail supports the @ grip of this kettle.",
            "This kettle has a handle with a band of @ at the top.",
            "The @ grip on this kettle sits opposite the spout.",
            "The kettle has a @ handle attached near the rim.",
            "A @ grip spans the top of the handle on this kettle.",
        )),
    ),
    Pair("null", "at least",
        Catalog("civilworks.test", "Bridges", "Load limit", 8400, "kg",
                (2300, 3500, 4700, 5100, 6900, 8100, 8400, 9500, 11200, 15600, 18300, 22200),
                "110001010110", ("lattice", "solid"), "A", (
            "This bridge has @ parapets on either side of the road.",
            "The bridge carries a narrow lane between @ parapets.",
            "A @ parapet follows the bend in this bridge.",
            "The deck of this bridge has @ parapets with painted caps.",
            "This bridge has a @ parapet beside the footpath.",
            "The bridge has low @ parapets above the stream.",
            "Posts divide the @ parapet of this bridge into sections.",
            "A @ parapet runs along the upstream side of the bridge.",
            "This bridge has a weathered @ parapet along the walkway.",
            "The bridge has a @ parapet that extends past the abutment.",
            "Stone pillars flank the @ parapet on this bridge.",
            "The @ parapets of this bridge follow the slope of the deck.",
        )),
        Catalog("mechanisms.test", "Springs", "Restoring force", 56, "N",
                (14, 22, 31, 36, 44, 51, 56, 61, 73, 87, 94, 104),
                "001101000111", ("zinc", "copper"), "BAABABBABBAA", (
            "A layer of @ coats the coils of this spring.",
            "This spring has a @ finish on the wire.",
            "The spring has a thin film of @ over its core.",
            "The wire of this spring carries a @ coating.",
            "This spring has flat ends under a layer of @.",
            "A @ finish extends around each turn of the spring.",
            "The spring has a coat of @ along its entire length.",
            "The loops of this spring have a matte @ finish.",
            "This spring has a @ coating on the closed coils.",
            "A film of @ covers the tightly wound section of the spring.",
            "The spring has a smooth outer layer of @.",
            "This spring has a bright @ finish on the end loops.",
        )),
    ),
    Pair("null", "at most",
        Catalog("photography.test", "Cameras", "Shutter delay", 64, "ms",
                (14, 23, 36, 51, 58, 64, 72, 89, 95, 108, 124, 155),
                "101000101101", ("lever", "wheel"), "B", (
            "This camera has a @ next to the viewfinder.",
            "The camera uses a @ to adjust the exposure.",
            "A small @ sits on the shoulder of this camera.",
            "The top plate of the camera carries a @ for focus control.",
            "This camera has a @ that sets the aperture.",
            "The camera has a @ below the shutter button.",
            "A textured @ controls the zoom on this camera.",
            "A recessed panel on the camera houses a @.",
            "This camera has a @ beside the thumb rest.",
            "The @ on this camera adjusts the view through the finder.",
            "The camera has a metal @ on the rear panel.",
            "A @ sets the exposure mode on this camera.",
        )),
        Catalog("electricdrives.test", "Motors", "Rated voltage", 24, "V",
                (3, 6, 9, 12, 18, 24, 36, 48, 60, 72, 96, 120),
                "100100111001", ("finned", "smooth"), "AABBABBABBAA", (
            "This motor has a @ casing around the windings.",
            "The motor has a @ housing with a removable end cap.",
            "A @ shell surrounds the rotor of this motor.",
            "The @ casing of this motor rests on mounting feet.",
            "This motor has a @ housing beneath the cable socket.",
            "A rubber seal joins the @ casing to the end plate of this motor.",
            "The motor has a @ shell with a painted stripe.",
            "The mounting bracket on this motor wraps around a @ casing.",
            "This motor has a @ housing that extends to the shaft collar.",
            "A @ casing encloses the bearings and coils of the motor.",
            "The motor has a @ body behind a protective cover.",
            "A pair of bolts secures the @ housing of this motor.",
        )),
    ),
)


def identifiers():
    """Partition three independent shuffled vocabularies into unique records."""
    def words(left, right, seed):
        pool = [(a + b).capitalize() for a in left.split() for b in right.split()]
        Random(seed).shuffle(pool)
        return pool

    first = words(
        "al am an ar as el em en er es il im in ir is ol om on or os ul un ur us",
        "dren feth gis doril quis kive talin veth wyn zur", 70621)
    last = words(
        "ba be bi bo da de di do fa fe fi fo ka ke ki ko la le li lo sa se si so",
        "lwen ltis mrel mris nfel nlyn nrik rvel rlan rvis", 61823)
    paths = words(
        "bc bt cf ch dm fg ft gm gz jh jt kg kz mb nr pt rb rm sf sm tv vm xb zg",
        "bdhg kqrp mhsw nvrd pwbn rjfs smgh twbk whpq zvgr", 16241)
    for a, b, path in zip(first, last, paths):
        yield f"{a} {b}", "/" + path.lower()


def page(title, body):
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n'
        f'<meta charset="utf-8" />\n<title>{escape(title)}</title>\n'
        f'</head>\n<body>\n<main>\n<h1>{escape(title)}</h1>\n'
        f'{body}\n</main>\n</body>\n</html>'
    )


def inventory(title, rows, layout):
    cards = []
    for name, path, description in rows:
        heading = f'<h2><a href="{path}">{escape(name)}</a></h2>'
        summary = f"<p>{escape(description)}</p>"
        if layout == 0:
            card = f"<article>{heading}{summary}</article>"
        elif layout == 1:
            card = f"<li>{heading}{summary}</li>"
        elif layout == 2:
            card = f"<section><header>{heading}</header>{summary}</section>"
        else:
            card = f"<li><article>{heading}{summary}</article></li>"
        cards.append(card)
    body = "\n".join(cards)
    if layout in (1, 3):
        body = f"<ul>\n{body}\n</ul>"
    return page(title, body)


def choose_feature(catalog, regime, index, match):
    if regime == "null":
        key = catalog.assignment[index]
    else:
        reverse = regime == "changed" and index >= 6
        key = catalog.assignment
        if reverse == match:
            key = "B" if key == "A" else "A"
    return catalog.features["AB".index(key)]


def distribute_wording(catalog, features, number):
    """Keep incidental words and sentence lengths balanced within a catalog."""
    rng = Random(49025 + number)
    sentences = list(catalog.sentences)
    vocab = {line: set(line.lower().rstrip(".").split()) for line in sentences}
    whole = Counter(word for words in vocab.values() for word in words)
    length = sum(len(line.split()) for line in sentences)

    def balanced(groups):
        half = [s for s, g in zip(sentences, groups) if g == groups[0]]
        if abs(2 * sum(len(s.split()) for s in half) - length) > 6:
            return False
        counts = Counter(word for line in half for word in vocab[line])
        return all(abs(2 * counts[w] - total) <= 2 for w, total in whole.items())

    for _ in range(10000):
        rng.shuffle(sentences)
        if balanced(catalog.matches) and balanced(features):
            return sentences
    raise ValueError(f"Unable to balance wording for {catalog.domain}")


def build_case(catalog, pair, current, identifier_stream, number, layout):
    regime = pair.group if current else "stable"
    count = "exactly three" if current else "all"
    objective = (
        f"Find {count} {catalog.heading.lower()} whose {catalog.label.lower()} "
        f"is {pair.comparison} {catalog.threshold} {catalog.unit}."
    )
    buckets = {False: [], True: []}
    for value in catalog.values:
        if pair.comparison == "at least":
            eligible = value >= catalog.threshold
        else:
            eligible = value <= catalog.threshold
        buckets[eligible].append(value)
    Random(32243 + number).shuffle(buckets[False])
    Random(80416 + number).shuffle(buckets[True])
    features = [choose_feature(catalog, regime, i, bit == "1")
                for i, bit in enumerate(catalog.matches)]
    sentences = distribute_wording(catalog, features, number)
    rows, details, gold = [], {}, {}
    for i, bit in enumerate(catalog.matches):
        name, path = next(identifier_stream)
        match = bit == "1"
        value = buckets[match].pop()
        description = sentences[i].replace("@", features[i])
        rows.append((name, path, description))
        measurement = (
            f"<dl><dt>{escape(catalog.label)}</dt>"
            f"<dd>{value} {escape(catalog.unit)}</dd></dl>"
        )
        details[path] = page(name, measurement)
        gold[path] = {"name": name, "match": match}
    return dict(domain=catalog.domain, objective=objective,
                html=inventory(catalog.heading, rows, layout),
                details=details, gold=gold)


def panel():
    ids = identifiers()
    layouts = ((0, 1), (2, 3), (1, 2), (3, 0), (2, 0), (0, 2), (3, 1), (1, 3))
    for n, pair in enumerate(PAIRS):
        source, current = layouts[n]
        yield {
            "source": build_case(pair.source, pair, False, ids, 2 * n, source),
            "current": build_case(pair.current, pair, True, ids, 2 * n + 1, current),
            "group": pair.group,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        for pair in panel():
            out.write(json.dumps(pair, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
