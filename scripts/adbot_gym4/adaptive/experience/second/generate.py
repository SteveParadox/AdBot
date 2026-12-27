"""Generate a fixed, offline reading-order challenge. No external inputs."""
import argparse
from dataclasses import dataclass
from html import escape
from itertools import product
import json
from pathlib import Path
from random import Random


@dataclass(frozen=True)
class Catalog:
    domain: str
    category: str
    request: str
    property: str
    comparison: str
    limit: int
    unit: str
    radius: int
    counts: tuple
    cues: tuple
    fittings: tuple
    features: tuple

    def objective(self):
        return self.request.format(
            category=self.category,
            prop=self.property,
            bound=f"{self.comparison} {self.limit} {self.unit}",
        )


CATALOGS = (
    Catalog(
        "lerimo.test", "pottery wheels",
        "Find all {category} with a {prop} of {bound}.",
        "motor power", "at least", 240, "W", 115, (87, 13),
        (
            ("stands on a pedestal", "rests on a floor stand"),
            ("clamps to a workbench", "sits on a tabletop frame"),
        ),
        (
            "has a split splash pan", "includes a tool tray", "uses a belt drive",
            "has a detachable wheel head", "accepts pinless bats",
        ),
        (
            "A foot pedal sets the speed", "A switch reverses the rotation",
            "The cord clips to the frame", "The housing has a matte finish",
            "A guard covers the drive",
        ),
    ),
    Catalog(
        "fenvori.test", "bird call recorders",
        "Which {category} have a {prop} of {bound}?",
        "startup delay", "at most", 85, "ms", 60, (75, 22),
        (
            ("responds to sound triggers", "wakes on an acoustic cue"),
            ("uses scheduled sessions", "operates on a timer"),
        ),
        (
            "fits a tree strap", "accepts a windscreen", "comes with a rain hood",
            "has a removable battery pack", "clips to a survey post",
        ),
        (
            "A gasket seals the lid", "A lamp indicates activity",
            "The case has a camouflage finish", "A flap protects the card slot",
            "The microphone faces forward",
        ),
    ),
    Catalog(
        "maveli.test", "orchard sprayers",
        "List all {category} whose {prop} is {bound}.",
        "tank capacity", "at least", 36, "L", 20, (40, 40),
        (
            ("has an amber fill cap", "has a blue fill cap"),
            ("has a green fill cap", "has a white fill cap"),
        ),
        (
            "includes a wand hook", "carries a hose reel", "uses a mesh filter",
            "has a drain tap", "takes a removable strainer",
        ),
        (
            "A latch secures the pump cover", "A sleeve protects the hose",
            "The handle has a rubber grip", "The nozzle accepts a spray shield",
            "A bracket holds the pressure gauge",
        ),
    ),
    Catalog(
        "tarsulo.test", "rescue throw bags",
        "Identify the {category} with a {prop} of {bound}.",
        "line length", "at least", 23, "m", 10, (80, 29),
        (
            ("fits a shore station", "mounts on a rescue raft"),
            ("clips to a waist belt", "attaches to a paddling vest"),
        ),
        (
            "has a mesh base", "uses a cord lock", "has a reinforced rim",
            "includes a packing loop", "features a reflective strip",
        ),
        (
            "A patch holds the inventory tag", "The fabric has a ripstop weave",
            "The seams have contrasting thread", "The line has a woven sheath",
            "A textured panel improves grip",
        ),
    ),
    Catalog(
        "virando.test", "weaving shuttles",
        "Which {category} have a {prop} of {bound}?",
        "mass", "at most", 150, "g", 75, (86, 20),
        (
            ("fits a travel loom", "works with a lap loom"),
            ("fits a studio loom", "works with a floor loom"),
        ),
        (
            "has a recessed grip", "carries a hinged spindle", "uses a ceramic eye",
            "has a polished nose", "takes a removable bobbin",
        ),
        (
            "The base has a wax finish", "A groove guides the thread",
            "The body has a curved profile", "A pin secures the axle",
            "The rim has a rounded edge",
        ),
    ),
    Catalog(
        "keravo.test", "telescope eyepieces",
        "Find all {category} whose {prop} is {bound}.",
        "eye relief", "at least", 17, "mm", 9, (30, 30),
        (
            ("bears a crescent emblem", "bears a comet emblem"),
            ("bears a star emblem", "bears a planet emblem"),
        ),
        (
            "includes a dust cap", "has a ribbed grip", "accepts a threaded filter",
            "uses a rubber eyecup", "fits a padded sleeve",
        ),
        (
            "The barrel has a satin finish", "A recess holds the maker mark",
            "The lens edges have a dark coating", "The retaining ring has slots",
            "The cap tether clips to the case",
        ),
    ),
    Catalog(
        "delantra.test", "chocolate molds",
        "List the {category} with a {prop} of {bound}.",
        "cavity volume", "at most", 25, "mL", 16, (72, 17),
        (
            ("produces tasting pieces", "forms pieces for sample boxes"),
            ("produces filled treats", "shapes novelty chocolates"),
        ),
        (
            "has a raised border", "uses a flexible liner", "has a rigid backing",
            "stacks on corner tabs", "includes a scraping guide",
        ),
        (
            "A spiral decorates the base", "The surface has a gloss finish",
            "The edge carries a batch stamp", "The underside has a support grid",
            "A hanging slot sits in the rim",
        ),
    ),
    Catalog(
        "sorveta.test", "soil probes",
        "Which {category} have a {prop} of {bound}?",
        "sampling depth", "at least", 48, "cm", 28, (79, 11),
        (
            ("serves vineyard surveys", "supports orchard fieldwork"),
            ("serves turf inspections", "supports lawn surveys"),
        ),
        (
            "uses a twist lock", "takes a replaceable tip", "has a folding handle",
            "includes a cleaning brush", "has a grooved shaft",
        ),
        (
            "The tube has a side opening", "A strap secures the case",
            "A collar keeps dirt off the grip", "A latch holds the sample sleeve",
            "The cutting edge has a bevel",
        ),
    ),
)


def stream(domain, *scope):
    """Keep identity, page position and measurement assignment independent."""
    seed = "/".join(map(str, ("reading-second-v1", domain, *scope)))
    return Random(seed)


# The Cartesian product makes every description unique. Each cue family
# contains 100 entries, with identical exposure to the other text choices.
DIMENSIONS = (2, 2, 5, 5)
CELLS = tuple(product(*(range(n) for n in DIMENSIONS)))


def select_cells(count, rng):
    """Draw a subset, then balance each nuisance factor to within one item.

    Each exchange changes only the current coordinate. An overfull level
    always has an occupied cell whose counterpart is empty in an underfull
    level, because the former has strictly more occupied cells.
    """
    occupied = set(rng.sample(CELLS, count))
    for axis, levels in enumerate(DIMENSIONS):
        target = [count // levels] * levels
        for i in rng.sample(range(levels), count % levels):
            target[i] += 1
        actual = [sum(cell[axis] == i for cell in occupied) for i in range(levels)]
        while actual != target:
            hi = rng.choice([i for i in range(levels) if actual[i] > target[i]])
            lo = rng.choice([i for i in range(levels) if actual[i] < target[i]])
            options = []
            for cell in CELLS:
                if cell[axis] == hi and cell in occupied:
                    other = cell[:axis] + (lo,) + cell[axis + 1:]
                    if other not in occupied:
                        options.append((cell, other))
            old, new = rng.choice(options)
            occupied.remove(old)
            occupied.add(new)
            actual[hi] -= 1
            actual[lo] += 1
    return occupied


def identifiers(rng, alphabet, length):
    seen = set()
    while len(seen) < 200:
        word = "".join(rng.choice(alphabet) for _ in range(length))
        if word not in seen:
            seen.add(word)
            yield word


def index(task):
    paths = identifiers(stream(task.domain, "path"), "abcdefghijklmnopqrstuvwxyz", 15)
    names = identifiers(stream(task.domain, "name"), "BCDFGHJKLMNPQRSTVWXYZ", 8)
    rows = []
    for family, cell in product(range(2), CELLS):
        lead, cue, fitting, feature = cell
        text = (
            f"{('The', 'This')[lead]} {task.category[:-1]} "
            f"{task.cues[family][cue]} and {task.fittings[fitting]}. "
            f"{task.features[feature]}."
        )
        code = next(names)
        rows.append((family, cell, "/" + next(paths), code[:4] + "-" + code[4:], text))
    stream(task.domain, "layout").shuffle(rows)
    parts = [f"<main><h1>{task.category}</h1><p>200 records</p>"]
    for _, _, path, name, text in rows:
        parts.append(
            f'<article><h2><a href="{path}">{name}</a></h2>'
            f'<p>{escape(text)}</p></article>'
        )
    return rows, "".join(parts) + "</main>"


def measurements(task, source, match):
    """Retain the full histogram under drift, including boundary cases."""
    rng = stream(task.domain, "pool", source, match)
    count = task.counts[source] if match else 100 - task.counts[source]
    near = max(1, count // 8)
    edge = 0 if match else 1
    distances = [edge] * near
    distances.extend(rng.randint(edge + 1, task.radius) for _ in range(count - near))
    direction = 1 if (task.comparison == "at least") == match else -1
    return [task.limit + direction * d for d in distances]


def state(task, rows, changed):
    facts = {}
    for family in range(2):
        source = 1 - family if changed else family
        rng = stream(task.domain, "assignment", changed, family)
        selected = select_cells(task.counts[source], rng)
        pools = {flag: measurements(task, source, flag) for flag in (False, True)}
        for values in pools.values():
            rng.shuffle(values)
        for cell in CELLS:
            match = cell in selected
            facts[family, cell] = pools[match].pop(), match
    details, gold = {}, {}
    for family, cell, path, name, _ in rows:
        value, match = facts[family, cell]
        details[path] = (
            f"<main><h1>{name}</h1><dl><dt>{task.property}</dt>"
            f"<dd>{value} {task.unit}</dd></dl></main>"
        )
        gold[path] = {"name": name, "match": match}
    return {"details": details, "gold": gold}


def challenge():
    for task in CATALOGS:
        rows, html = index(task)
        common = dict(
            objective=task.objective(), html=html, domain=task.domain,
            **state(task, rows, False),
        )
        yield dict(common, variant="stable")
        yield dict(common, variant="shifted", after=state(task, rows, True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        for row in challenge():
            out.write(json.dumps(row, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
