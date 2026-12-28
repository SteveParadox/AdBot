"""Write the deterministic public development panel to the specified JSONL file."""

import argparse
import json
import random
from html import escape
from itertools import combinations
from pathlib import Path

SEED = 87104529

# A catalog specification gives a host, heading, measurement, bound, goal,
# paragraph, secondary heading and a short list of parts common to the type.
PAIRS = [
    (
        "stable", 1, "mm", ("polished finish", "brushed finish"),
        (
            "dulvona", "Handbells", "Mouth diameter", 76,
            "List the names of all handbells with a mouth diameter of at least 76 mm.",
            "This handbell has a {}.",
            "Bell parts", ("Wooden grip", "Clapper strap", "Brass skirt"),
        ),
        (
            "kaivett", "Watering cans", "Handle clearance", 108,
            "Give the names of exactly three watering cans whose handle clearance is no less than 108 mm.",
            "A {} covers this watering can.",
            "Fittings", ("Curved handle", "Removable rose", "Tapered spout"),
        ),
    ),
    (
        "stable", -1, "cm", ("scarlet trim", "navy trim"),
        (
            "arvenlo", "Picnic blankets", "Folded width", 41,
            "For all picnic blankets with a folded width of at most 41 cm, give their names.",
            "{} runs around the edge of this picnic blanket.",
            "Textile details", ("Quilted lining", "Corner loops", "Canvas backing"),
        ),
        (
            "mirevix", "Accordion cases", "Inside depth", 24,
            "What are the names of exactly three accordion cases with an inside depth of no more than 24 cm?",
            "The edge of this accordion case has {}.",
            "Case features", ("Padded interior", "Shoulder strap", "Metal clasps"),
        ),
    ),
    (
        "stable", 1, "mm", ("round window", "square window"),
        (
            "tarnelo", "Model locomotives", "Wheelbase", 81,
            "Report the names of all model locomotives whose wheelbase is no less than 81 mm.",
            "The cab of this model locomotive has a {}.",
            "Exterior parts", ("Molded chimney", "Front coupler", "Cab roof"),
        ),
        (
            "weskira", "Bird feeders", "Perch length", 63,
            "Can you name exactly three bird feeders with a perch length of at least 63 mm?",
            "A {} is set into the side of this bird feeder.",
            "Feeder parts", ("Seed tray", "Hanging loop", "Hinged lid"),
        ),
    ),
    (
        "changed", -1, "g", ("spiral emblem", "star emblem"),
        (
            "levoria", "Ceramic pitchers", "Empty mass", 950,
            "Give the names of all ceramic pitchers with an empty mass of no more than 950 g.",
            "A {} decorates this ceramic pitcher.",
            "Form", ("Pouring lip", "Loop handle", "Foot ring"),
        ),
        (
            "pelgrin", "Tool chests", "Unladen mass", 3600,
            "Find exactly three tool chests with an unladen mass of at most 3600 g and list their names.",
            "This tool chest bears a {} on its lid.",
            "Hardware", ("Drawer pulls", "Side grips", "Latch plate"),
        ),
    ),
    (
        "changed", 1, "cm", ("striped border", "dotted border"),
        (
            "solmira", "Market umbrellas", "Canopy diameter", 170,
            "Give the names of all market umbrellas whose canopy diameter is at least 170 cm.",
            "This market umbrella has a {} along the canopy.",
            "Frame and cover", ("Wooden pole", "Fabric panels", "Metal ribs"),
        ),
        (
            "ferrivo", "Bass drums", "Shell depth", 39,
            "For a shell depth of no less than 39 cm, return the names of exactly three bass drums.",
            "A {} runs around the head of this bass drum.",
            "Drum hardware", ("Tension rods", "Hoops", "Mounting bracket"),
        ),
    ),
    (
        "changed", -1, "mm", ("scalloped edge", "straight edge"),
        (
            "norvella", "Bookends", "Base width", 126,
            "Name all bookends with a base width of at most 126 mm.",
            "The upright panel of this bookend has a {}.",
            "Construction", ("Felt pads", "Upright panel", "Base plate"),
        ),
        (
            "breluna", "Soap dishes", "Overall length", 139,
            "Name exactly three soap dishes whose overall length is no more than 139 mm.",
            "A {} frames this soap dish.",
            "Dish details", ("Drainage slots", "Raised feet", "Recessed center"),
        ),
    ),
    (
        "neutral", 1, "cm", ("copper badge", "silver badge"),
        (
            "hyravel", "Bicycle baskets", "Mounting width", 18,
            "What are the names of all bicycle baskets with a mounting width of at least 18 cm?",
            "A {} sits on the front of this bicycle basket.",
            "Basket fittings", ("Handlebar hooks", "Wire rim", "Carrying handle"),
        ),
        (
            "tolivon", "Metronomes", "Case height", 22,
            "Select exactly three metronomes with a case height of no less than 22 cm and report their names.",
            "This metronome displays a {} on its case.",
            "Visible parts", ("Tempo scale", "Pendulum arm", "Winding key"),
        ),
    ),
    (
        "neutral", -1, "g", ("an oval handle", "a rectangular handle"),
        (
            "vaspeli", "Hand mirrors", "Total mass", 245,
            "Name all hand mirrors with a total mass of no more than 245 g.",
            "This hand mirror has {}.",
            "Mirror parts", ("Glass disc", "Protective back", "Hanging loop"),
        ),
        (
            "zelvori", "Garden trowels", "Tool mass", 285,
            "List the names of exactly three garden trowels whose tool mass is at most 285 g.",
            "{} is fitted to this garden trowel.",
            "Components", ("Steel blade", "Wrist strap", "Metal collar"),
        ),
    ),
]


BLOCKS = {
    size: [[k in slots for k in range(4)] for slots in combinations(range(4), size)]
    for size in (1, 2, 3)
}


def balanced_block(rng, counts):
    """Balance positions across catalogs and as closely as possible within groups."""
    while True:
        rows = [rng.choice(BLOCKS[count]) for count in counts]
        if all(sum(column) == 3 and 0 < sum(column[:3]) < 3 for column in zip(*rows)):
            neutral = rng.choice(BLOCKS[2])
            return rows + [neutral, [not bit for bit in neutral]]


def draw_orders(rng):
    middle = rng.sample([1, 2, 3], 3) + rng.sample([1, 2, 3], 3)
    blocks = [
        balanced_block(rng, [2] * 6),
        balanced_block(rng, middle),
        balanced_block(rng, [4 - n for n in middle]),
    ]
    return [a + b + c for a, b, c in zip(*blocks)]


def orders(rng):
    while True:
        rows = draw_orders(rng)
        if len({tuple(row[:4]) for row in rows}) != 6:
            continue
        patterns = ["".join("1" if bit else "0" for bit in row) for row in rows]
        if any(x in pattern for pattern in patterns
               for x in ("00000", "11111", "101010", "010101")):
            continue
        return rows


def paired_orders(rng):
    source = orders(rng)
    while True:
        current = orders(rng)
        overlap = [sum(x and y for x, y in zip(a, b)) for a, b in zip(source, current)]
        if sum(overlap) == 24 and min(overlap) >= 2 and max(overlap) <= 4:
            return source, current


def item_names(rng):
    def pool(starts, endings):
        words = [a + b for a in starts.split() for b in endings.split()]
        rng.shuffle(words)
        return words
    first = pool("Br C D F Gr H J K L M N P R S T V",
                 "adal elin ivar olun uver avin eron isel omar unel osen alet")
    second = pool("B Cl Dr Fl G Kr Bl Gl Sh Pl W Tr Z Y Pr Th",
                  "anda elle essa orren ina ona ara ilo avo ora ine uma")
    return iter(a + " " + b for a, b in zip(first, second))


def cue_indices(rng, outcomes, positive, mode):
    if mode == "neutral":
        indices = [None] * 12
        for start in (0, 4, 8):
            for outcome in (True, False):
                slots = [k for k in range(start, start + 4) if outcomes[k] == outcome]
                a, b = rng.sample(slots, 2)
                indices[a], indices[b] = 0, 1
        return indices
    return [
        positive ^ int(not match) ^ int(mode == "changed" and i >= 4)
        for i, match in enumerate(outcomes)
    ]


def document(title, body):
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<title>{escape(title)}</title></head><body><main>'
        f'<h1>{escape(title)}</h1>{body}</main></body></html>'
    )


def article(name, path, sentence, heading, features, layout):
    link = f'<h2><a href="{path}">{escape(name)}</a></h2>'
    paragraph = "<p>" + escape(sentence) + "</p>"
    heading = "<h3>" + escape(heading) + "</h3>"
    items = "<ul>" + "".join("<li>" + escape(x) + "</li>" for x in features) + "</ul>"
    layouts = [
        link + paragraph + heading + items,
        f"<header>{link}</header><section>{heading}{items}</section>{paragraph}",
        link + f"<div>{paragraph}</div><section>{heading}{items}</section>",
        f"<header>{link}</header>{heading}{items}<div>{paragraph}</div>",
    ]
    return "<article>" + layouts[layout] + "</article>"


def inventory(rng, names, spec, direction, unit, cues, positive, mode, outcomes, layout):
    host, title, measure, bound, goal, template, subtitle, parts = spec
    cue_ids = cue_indices(rng, outcomes, positive, mode)
    spread = max(6, bound // 4)
    offsets = {
        True: [0, 1] + rng.sample(range(2, spread + 1), 4),
        False: [-1] + rng.sample(range(-spread, -1), 5),
    }
    for values in offsets.values():
        rng.shuffle(values)
    cards, details, gold = [], {}, {}
    for match, cue in zip(outcomes, cue_ids):
        name = next(names)
        path = "/%020x" % rng.getrandbits(80)
        value = bound + direction * offsets[match].pop()
        sentence = template.format(cues[cue])
        sentence = sentence[0].upper() + sentence[1:]
        cards.append(article(name, path, sentence, subtitle, parts, layout))
        field = f"<dl><dt>{escape(measure)}</dt><dd>{value} {unit}</dd></dl>"
        details[path] = document(name, field)
        gold[path] = {"name": name, "match": match}
    return {
        "domain": host + ".invalid",
        "objective": goal,
        "html": document(title, "".join(cards)),
        "details": details,
        "gold": gold,
    }


def generate():
    rng = random.Random(SEED)
    names = item_names(rng)
    source, current = paired_orders(rng)
    positives = rng.sample([1, 1, 0], 3) + rng.sample([0, 0, 1], 3) + rng.sample([0, 1], 2)
    layouts = rng.sample([0, 1, 2, 3] * 2, 8)
    rows = []
    for i, (group, direction, unit, cues, left, right) in enumerate(PAIRS):
        common = direction, unit, cues, positives[i]
        rows.append({
            "source": inventory(rng, names, left, *common, "stable", source[i], layouts[i]),
            "current": inventory(rng, names, right, *common, group, current[i], layouts[i] ^ 1),
            "group": group,
        })
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        for row in generate():
            print(json.dumps(row, sort_keys=True, separators=(",", ":")), file=out)
