"""Build eight deterministic development pairs from invented catalogue entries."""

import argparse
import hashlib
import json
import random
from dataclasses import dataclass
from html import escape
from pathlib import Path


@dataclass(frozen=True)
class Inventory:
    site: str
    plural: str
    singular: str
    field: str
    unit: str
    limit: int
    values: tuple
    rows: str  # name | two components | observation completing the subject


@dataclass(frozen=True)
class Pair:
    group: str
    direction: str
    associated: str
    other: str
    source: Inventory
    current: Inventory


PAIRS = (
    Pair(
        "stable", "at most", "brass hinges", "steel hinges",
        Inventory(
            "pigment-nook", "Studio easels", "studio easel", "Mass", "g", 5200,
            (3820, 4210, 4580, 4700, 5070, 5200, 5340, 5660, 5960, 6030, 6460, 6900),
            """
Thistle Vale|maple rails|felt pads|has a scalloped edge on the paint ledge
Copper Rain|ash legs|linen strap|carries a brush cup on the left upright
Cinder Pool|beech frame|leather loop|folds flat against its back leg
Glade Song|pine braces|rubber feet|holds a rag hook just below the tray
Mint Crossing|oak posts|cork lining|has a rounded slot for a palette knife
Slate Fable|beech legs|cotton tape|shows a faint grain pattern on the front rail
Wren Ink|maple frame|ceramic knob|has a thumb rest on the top clamp
Quiet Dune|poplar struts|wool pads|rests on splayed front legs
Pond Kite|ash posts|leather tabs|has a pencil groove along the lower support
Moss Vault|pine frame|canvas pocket|keeps a folding shelf behind the canvas rest
Gorse Bend|oak legs|rubber pads|has a carved leaf on the adjusting knob
Birch Nocturne|poplar rails|cork feet|supports a removable watercolor board
""",
        ),
        Inventory(
            "wicket-glen", "Garden gates", "garden gate", "Panel width", "mm", 950,
            (765, 810, 855, 900, 930, 950, 965, 995, 1040, 1075, 1110, 1190),
            """
Wheat Rill|cedar boards|iron latch|has a shallow arch over the central pickets
Fennel Rock|oak stiles|rope pull|closes against a beveled stop
Barley Rook|larch rails|bronze bolt|carries a diamond cutout above the latch
Alder Noon|pine slats|copper cap|has a sloping top rail
Shaded Mint|chestnut panels|iron ring|shows a fan of narrow slats at the crown
Sparrow Mere|elm boards|zinc pins|has a foot catch near the bottom corner
Lantern Bank|spruce rails|bronze latch|frames an open square in its upper panel
Clay Bramble|cedar pickets|ceramic pull|has a hollow for the latch cord
Summer Dike|oak boards|zinc bolt|shows a diagonal brace on the inner face
Briar Mist|pine stiles|copper studs|has a smooth cap on each outer post
Raven Meadow|elm pickets|iron pin|swings inward toward the path
Ivy Ferry|larch slats|leather pull|has a half moon cut into the middle board
""",
        ),
    ),
    Pair(
        "changed", "at least", "ash hoops", "steel hoops",
        Inventory(
            "mallet-commons", "Bass drums", "bass drum", "Shell depth", "mm", 360,
            (255, 280, 310, 325, 340, 355, 360, 375, 390, 415, 440, 460),
            """
Meadow Pulse|maple shell|calfskin heads|has a small port near the lower rim
Velvet Orbit|birch shell|nylon cords|rests in a curved cradle
Foam Harbor|beech plies|bronze lugs|carries a painted sun on the front head
Drift Chord|walnut shell|cotton ropes|has a sliding damper inside the shell
Lapis Leap|poplar shell|felt strip|shows a dark stripe around the middle
Petal March|maple plies|leather tabs|has a padded saddle for the beater
Nimbus Hall|cherry shell|chrome lugs|sits on adjustable spurs
Brook Parade|oak staves|hemp ropes|has a polished vent surround
Dust Cadence|birch plies|rubber tips|shows a speckled finish on the shell
Lark Transit|beech shell|felt ring|has a reinforced patch at the striking point
Pebble Echo|oak shell|linen cords|carries a strap loop beside the tension rods
Honey Rhythm|poplar plies|bronze hooks|has a recessed badge under the top lug
""",
        ),
        Inventory(
            "runoff-yard", "Rain barrels", "rain barrel", "Empty mass", "kg", 32,
            (21, 24, 26, 27, 29, 31, 32, 34, 36, 37, 41, 44),
            """
Linden Splash|oak staves|brass tap|has a recessed inlet for a downpipe
Poppy Furrow|cedar lid|copper screen|catches leaves in a removable basket
Dove Run|larch staves|rubber washer|has a raised lip around the lid
Fir Swale|pine base|bronze spout|drains through an outlet near the base
Olive Wake|chestnut staves|linen filter|has a finger hole in the lid
Beetle Crown|oak lid|ceramic handle|carries a small overflow spout on the back
June Marsh|cedar staves|brass plug|shows a carved waterline on the inside
Madder Brook|larch base|copper tap|has a flat rear face against the wall
Dawn Polder|pine staves|nylon mesh|collects water under a slanted cover
Hazel Shower|chestnut lid|rubber seal|has a notch for a watering hose
Reed Drift|elm staves|bronze tap|stands on a low wooden ring
Night Orchard|oak base|copper plug|has a removable inspection panel in the lid
""",
        ),
    ),
    Pair(
        "null", "at most", "nylon webbing", "cotton webbing",
        Inventory(
            "shutter-lane", "Camera straps", "camera strap", "Band width", "mm", 45,
            (21, 26, 32, 34, 39, 45, 47, 49, 52, 55, 58, 62),
            """
Sand Prism|suede pad|brass clips|has a curved pad at the neck
Hearth Gleam|linen lining|steel rings|carries a tiny pocket for a lens cap
Mist Mosaic|wool sleeve|acetal buckle|has an embroidered arrow by the slider
Sable Light|leather tabs|aluminum hooks|clips onto a split ring at each end
Jade Window|felt lining|bronze rings|has a narrow loop for a remote release
Sunlit Quarry|rubber backing|steel buckles|shows a zigzag seam along the edges
Tern Leap|canvas pad|brass rings|has a sliding keeper for the loose tail
Plum Parallax|silk trim|leather tabs|rests flat across the shoulder
Iris Grain|cork pad|acetal clips|has a dotted grip on the underside
Glow Pasture|suede tabs|steel hooks|tapers at the camera end
Nettle Glass|felt sleeve|aluminum rings|has a folded tab beside the buckle
Cedar Flash|linen pad|brass studs|shows a pale border around the pad
""",
        ),
        Inventory(
            "siesta-bluff", "Patio hammocks", "patio hammock", "Packed mass", "g", 1600,
            (880, 1040, 1170, 1280, 1490, 1600, 1660, 1720, 1840, 1930, 2080, 2150),
            """
Mango Cove|linen bed|steel loops|has a hanging pouch on the right edge
Violet Basin|canvas sling|hemp rope|ends in a fan of braided cords
Pine Leisure|polyester bed|ash bars|has a matching roll behind the headrest
Beeswax Bay|jute mesh|brass rings|shows a diamond weave in the center
Saffron Snooze|canvas bed|pine bars|has a tasseled fringe along the sides
Gull Recess|linen sling|steel hooks|folds into a pocket under the foot end
Hush Prairie|hemp mesh|oak bars|has a striped panel down the middle
Golden Hollow|polyester sling|jute cords|hangs from gathered ends
Teal Daybreak|linen mesh|aluminum rings|has a scalloped trim at the foot
Drizzle Bower|canvas sling|beech bars|holds a detachable neck cushion
Shell Pause|polyester mesh|hemp ties|has a loop for rolling up the bed
Fern Canopy|jute bed|steel rings|shows a row of knots along the border
""",
        ),
    ),
    Pair(
        "stable", "at least", "walnut frame", "oak frame",
        Inventory(
            "quickglass-court", "Wall mirrors", "wall mirror", "Reflective height", "mm", 650,
            (400, 450, 510, 580, 610, 635, 650, 690, 720, 785, 820, 960),
            """
Clover Fjord|silvered glass|brass clips|has a narrow bevel along the glass
Pale Fjord|copper backing|linen cord|hangs from a concealed loop
Coral Flight|float glass|felt strips|has an arched top and a flat base
Lemon Arcade|silver backing|steel brackets|shows a fluted border around the pane
Rye Luster|tinted glass|bronze hooks|has a small shelf below the glass
Moonlit Spin|plywood back|wool pads|rests flush against the wall
Flax Portal|silvered glass|cork corners|has a fan carving at the crown
Pearl Orchard|lacquered back|brass wire|hangs with its long edges upright
Silver Moor|float glass|leather loop|has a raised bead around the inner edge
Lilac Arc|silver backing|iron hooks|shows a pale inlay at each corner
Swallow Beam|clear glass|copper pins|has a flat ledge on the lower rail
Thyme Halo|fiberboard back|steel wire|has rounded corners on the upper edge
""",
        ),
        Inventory(
            "platter-terrace", "Serving trays", "serving tray", "Carrying capacity", "kg", 7,
            (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12),
            """
Fig Ribbon|slate base|brass handles|has inset grips at the short ends
Mulberry Row|birch base|cork pads|carries a painted vine along the rim
Tea Promenade|glass insert|leather grips|has a lip around the glass
Nutmeg Arch|bamboo base|bronze pins|rests on low corner blocks
Plum Current|ceramic tiles|felt feet|shows a checker pattern on the base
Sesame Quill|maple insert|iron handles|has thumb grooves inside the handles
Paprika Crest|steel liner|rubber pads|has a shallow well for a sauce pot
Tarragon Rim|ash base|linen mat|has a curved rail along each side
Berry Ledger|marble insert|brass pins|shows a pale vein through the middle
Lime Harbor|woven cane|suede grips|has a removable liner under the weave
Apricot Curve|cherry base|copper handles|has an oval opening at each end
Salt Garden|porcelain insert|cork feet|carries a painted sprig in one corner
""",
        ),
    ),
    Pair(
        "changed", "at most", "silicone gasket", "nitrile gasket",
        Inventory(
            "campfire-switch", "Field lanterns", "field lantern", "Mass", "g", 600,
            (245, 310, 390, 455, 520, 600, 615, 675, 720, 770, 845, 910),
            """
Otter Beacon|aluminum body|glass lens|has a wire guard around the lens
Acorn Glow|steel cage|acrylic lens|stands on a splayed foot
Ridge Ember|brass handle|glass globe|has a folding hook atop the handle
Cave Lumen|polycarbonate shell|copper contacts|shows a white band around the base
Marsh Flicker|steel body|rubber grip|has a recessed switch on the front
Cricket Spark|ceramic socket|aluminum fins|carries a small reflector behind the bulb
Granite Aurora|brass cage|linen strap|has a handle that folds against the side
Trail Shimmer|glass globe|steel clips|has a rotating shade over the globe
Glow Bracken|aluminum cap|nylon loop|casts a broad circle through the diffuser
Bison Dawn|brass body|acrylic cover|has a knurled ring around the dial
Aster Wick|steel handle|glass dome|rests on a ribbed base
Copper Moth|polycarbonate lens|rubber feet|has a sliding cover over the charge port
""",
        ),
        Inventory(
            "brine-wicket", "Pickling jars", "pickling jar", "Mouth diameter", "mm", 95,
            (56, 63, 70, 78, 86, 95, 98, 102, 107, 115, 120, 125),
            """
Dill Folio|green glass|steel clasp|has a faint ridge below the neck
Tansy Crock|stoneware body|glass lid|shows a glazed band at the shoulder
Cumin Ledge|clear glass|wire bail|has a hinged lid with a flat top
Pippin Salt|porcelain body|ceramic lid|rests on an unglazed foot
Sorrel Wave|amber glass|steel loop|has a shallow recess on the base
Basil Shell|clear glass|acrylic cap|has a smooth panel for a label
Onion Vale|stoneware body|porcelain knob|carries a painted sprig on the lid
Pepper Rind|blue glass|steel band|has vertical ribs around the body
Clove Field|clear glass|polypropylene lid|shows a raised dot beside the rim
Quince Row|porcelain body|steel clasp|has a thumb pad on the catch
Caraway Bud|amber glass|glass cap|has a wide groove under the collar
Fennel Quilt|green glass|ceramic lid|shows a spiral pressed into the base
""",
        ),
    ),
    Pair(
        "null", "at least", "steel base", "cast iron base",
        Inventory(
            "slipmill-studio", "Pottery wheels", "pottery wheel", "Wheelhead diameter", "mm", 310,
            (190, 205, 235, 260, 280, 295, 310, 325, 340, 355, 380, 400),
            """
Silt Song|aluminum wheelhead|rubber belt|has a split pan around the wheelhead
Glaze Bell|polypropylene pan|steel spindle|rests on adjustable foot pads
Kaolin Crest|bronze bearing|plastic splash guard|has a raised ridge on the splash guard
Clay Tide|stoneware bat|aluminum rim|shows concentric rings on the bat
Ochre Drum|copper windings|rubber pedal|has a foot control on a coiled lead
Pumice Dusk|steel shaft|acrylic tray|holds a removable sponge cup
Shale Ripple|aluminum bat|nylon belt|has a slotted rail for trimming tools
Azure Slab|plastic pan|brass pins|has a drain hole beside the pan seam
Lava Crescent|steel wheelhead|rubber mat|carries a direction switch under the worktop
Chalk Bloom|polyethylene guard|aluminum tray|has a tool shelf behind the guard
Vessel Dusk|steel rim|bronze bushings|shows a line of dots on the control dial
Slip Horizon|aluminum wheelhead|plastic pan|has a shallow groove around the rim
""",
        ),
        Inventory(
            "clamp-quarry", "Bench vises", "bench vise", "Jaw opening", "mm", 140,
            (65, 80, 95, 105, 115, 125, 140, 145, 155, 170, 180, 200),
            """
Forge Cricket|steel jaws|bronze nut|has a smooth anvil behind the fixed jaw
Rust Orchard|aluminum pads|iron body|holds a pair of removable jaw liners
Mica Clasp|copper liners|steel screw|has a sliding bar through the screw head
Anvil Drift|iron jaws|brass collar|shows a graduation mark beside the swivel
Bolt Slope|steel spindle|rubber grips|has a curved end on the release lever
Slate Grip|bronze bushing|steel pads|rests on a round mounting flange
Emery Hill|nylon covers|iron slide|has a V groove in the lower jaw
Ore Pool|steel bar|copper caps|carries a stop at each end of the bar
Cinder Spur|aluminum liners|steel handle|has a thumb screw on the swivel
Magnet Hollow|brass guide|iron body|shows a painted line down the moving jaw
Foundry Wisp|steel jaws|rubber bumpers|has a dust shield above the screw
Flint Latch|bronze nut|steel slide|has a slot for a pipe beneath the main jaws
""",
        ),
    ),
    Pair(
        "stable", "at most", "ash handle", "beech handle",
        Inventory(
            "snowbank-depot", "Snow shovels", "snow shovel", "Blade width", "mm", 480,
            (270, 310, 345, 400, 455, 480, 495, 515, 535, 570, 590, 620),
            """
Frost Halo|aluminum blade|rubber grip|has a curled lip along the scoop
Winter Thicket|plastic blade|steel edge|shows a row of ribs on the blade
Ice Parade|steel scoop|leather loop|has a hanging loop under the grip
Pale Caper|polyethylene blade|brass rivets|has a flat panel at the back of the scoop
Sleet Bend|aluminum shaft|nylon edge|carries a replaceable strip along the bottom
Fir Glacier|steel blade|rubber collar|has a padded grip midway down the shaft
Swan Flurry|plastic scoop|aluminum edge|has a rounded corner on each side
Birch Frost|steel ferrule|fiberglass blade|has a locking pin above the blade
Pine Plume|aluminum scoop|cork pad|shows a pressed ridge in the center
Icy Finch|nylon blade|steel rivets|has a deep socket behind the scoop
Rime Creek|polypropylene scoop|rubber edge|has a tapered neck below the grip
Boreal Comet|steel blade|leather grip|rests on a straight scraping edge
""",
        ),
        Inventory(
            "crumb-scallop", "Pastry brushes", "pastry brush", "Mass", "g", 75,
            (29, 35, 41, 54, 66, 75, 78, 83, 92, 100, 107, 118),
            """
Honey Whorl|nylon bristles|steel ferrule|has a rounded tuft at the tip
Sugar Knot|silicone bristles|cotton cord|hangs from a loop through the handle
Crust Ripple|boar bristles|brass band|has a flat edge for glazing dough
Toffee Brook|horsehair tuft|aluminum collar|shows a carved star above the collar
Raisin Gleam|silicone head|steel pin|has a detachable head with a pull tab
Vanilla Spire|nylon fibers|copper band|has a thumb hollow on the front
Custard Moor|boar bristles|steel collar|fans out toward the tips
Cocoa Plover|silicone tuft|nylon loop|has a slanted edge on the tuft
Butter Lane|nylon bristles|brass pins|has a groove around the end of the handle
Almond Drift|horsehair bristles|steel band|shows a dark stripe across the bristles
Malt Blossom|silicone head|brass rivet|has a flexible neck behind the head
Flour Vale|boar bristles|aluminum ferrule|has a small hanging hole near the end
""",
        ),
    ),
    Pair(
        "stable", "at least", "pine boards", "cedar boards",
        Inventory(
            "nestbox-rill", "Birdhouses", "birdhouse", "Floor area", "cm²", 170,
            (95, 110, 125, 140, 155, 165, 170, 180, 195, 205, 225, 255),
            """
Finch Perch|copper roof|brass nails|has a round entrance under the eaves
Wagtail Haven|clay tiles|iron hook|hangs from a hook on the roof ridge
Nuthatch Knoll|slate roof|steel screws|has a side door for cleaning
Robin Bluff|cork lining|brass catch|has a shallow canopy above the opening
Sparrow Arch|birch shingles|copper wire|shows a carved feather on the front
Heron Shade|steel roof|oak pegs|has a narrow vent below each eave
Swallow Court|bark trim|hemp cord|hangs from a braided loop
Dunlin Path|zinc cap|brass screws|has a hinged roof for inspection
Kestrel Wood|oak shingles|iron latch|has drainage holes in the floor
Pipit Bay|slate tiles|copper nails|shows a pattern of leaves on the side
Warbler Den|cork roof|steel bracket|mounts against a tree with a back plate
Bunting Rise|ceramic tiles|brass pins|has a low ledge inside the entrance
""",
        ),
        Inventory(
            "marionette-aisle", "Puppet theaters", "puppet theater", "Stage width", "cm", 80,
            (45, 51, 58, 64, 69, 76, 80, 86, 90, 98, 110, 127),
            """
Velvet Tern|cotton curtains|brass rings|has a scalloped valance over the stage
Fable Ferry|felt backdrop|steel rod|shows a painted river on the back panel
Button Moonrise|silk drapes|linen cords|has a pull cord behind the left wing
Harlequin Moss|canvas screen|oak pegs|has a slot for sliding scenery into place
Tinsel Ravine|velvet curtains|brass clips|carries a row of stars above the opening
Mask Meadow|muslin backdrop|iron hooks|has a foldout ledge for hand puppets
Ribbon Quest|wool curtains|copper rings|has a low arch around the stage
Paper Troubadour|linen screen|bamboo rod|shows a painted border of vines
Gingham Spell|cotton drapes|steel pins|has a prop shelf below the stage
Castle Glimmer|velvet backdrop|silk tassels|has a flag on each upper corner
Jester Cove|canvas curtains|brass rod|has a sliding panel in the floor
Tale Lantern|felt screen|cotton ties|has a small door in the right wing
""",
        ),
    ),
)


def rng(site, purpose):
    return random.Random(f"last-catalogs-2/{site}/{purpose}")


def eligibility(site, changing):
    draw = rng(site, "positions")
    while True:
        positions = set(draw.sample(range(4), 2) + draw.sample(range(4, 12), 4))
        # Reversal at the midpoint preserves equal variant counts only with a 3/3 split.
        if not changing or len(positions.intersection(range(6))) == 3:
            return [i in positions for i in range(12)]


def features(site, matches, relation):
    if relation == "changed":
        return matches[:6] + [not hit for hit in matches[6:]]
    if relation == "null":
        draw = rng(site, "independent feature")
        positions = set()
        for section in (range(4), range(4, 12)):
            for label in (True, False):
                choices = [i for i in section if matches[i] == label]
                positions.update(draw.sample(choices, len(choices) // 2))
        return [i in positions for i in range(12)]
    return matches


def document(title, content):
    return (
        '<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8">'
        f'<title>{escape(title)}</title></head>\n<body>\n<main>\n'
        f'<h1>{escape(title)}</h1>\n{content}\n</main>\n</body>\n</html>'
    )


def objective(inv, direction, current, style):
    items = ("exactly three " if current else "all ") + inv.plural.lower()
    field = inv.field.lower()
    article = "an" if field[0] in "aeiou" else "a"
    bound = f"{direction} {inv.limit} {inv.unit}"
    return (
        f"Find {items} with {article} {field} of {bound}. Give their names.",
        f"List the names of {items} whose {field} is {bound}.",
        f"Name {items} with {article} {field} of {bound}.",
        f"Identify {items} whose {field} is {bound}. Return their names.",
    )[style % 4]


def make_case(pair, current, style):
    inv = pair.current if current else pair.source
    relation = pair.group if current else "stable"
    matches = eligibility(inv.site, relation == "changed")
    associated = features(inv.site, matches, relation)

    buckets = {True: [], False: []}
    for value in inv.values:
        qualifies = value <= inv.limit if pair.direction == "at most" else value >= inv.limit
        buckets[qualifies].append(value)
    for label, values in buckets.items():
        rng(inv.site, f"numbers {label}").shuffle(values)

    articles, details, gold = [], {}, {}
    order = rng(inv.site, "component order")
    names = inv.rows.strip().splitlines()
    rng(inv.site, "article order").shuffle(names)
    for i, line in enumerate(names):
        name, left, right, observation = line.split("|")
        key = hashlib.sha256(f"{inv.site}/{name}".encode()).hexdigest()[:18]
        path = f"/{key}"
        chosen = pair.associated if associated[i] else pair.other
        parts = [left, right, chosen]
        order.shuffle(parts)
        heading = ("Materials", "Components", "Construction", "Materials and fittings")[style % 4]
        listing = "".join(f"<li>{escape(part)}</li>" for part in parts)
        materials = f"<h3>{heading}</h3>\n<ul>{listing}</ul>"
        subject = "This" if (style + i) % 3 else "The"
        sentence = f"<p>{subject} {inv.singular} {escape(observation)}.</p>"
        content = (materials, sentence) if style % 3 == 1 else (sentence, materials)
        articles.append("\n".join((
            "<article>",
            f'<h2><a href="{path}">{escape(name)}</a></h2>',
            *content,
            "</article>",
        )))
        value = buckets[matches[i]].pop()
        details[path] = document(
            name, f"<dl><dt>{inv.field}</dt><dd>{value} {inv.unit}</dd></dl>"
        )
        gold[path] = {"name": name, "match": matches[i]}

    return {
        "domain": f"{inv.site}.invalid",
        "objective": objective(inv, pair.direction, current, style),
        "html": document(inv.plural, "\n".join(articles)),
        "details": details,
        "gold": gold,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="output JSONL file, e.g. panel.jsonl")
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        for i, pair in enumerate(PAIRS):
            entry = {
                "source": make_case(pair, False, i),
                "current": make_case(pair, True, (i * 3 + 1) % 8),
                "group": pair.group,
            }
            out.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
