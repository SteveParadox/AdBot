#!/usr/bin/env python3
"""Produce deterministic offline catalog fixtures using the standard library."""

import hashlib
import html
import itertools
import json
import operator
from dataclasses import dataclass
from pathlib import Path
import sys


@dataclass(frozen=True)
class Catalog:
    domain: str
    category: str
    objective: str
    field: str
    unit: str
    test: object
    cutoff: int
    minimum: int
    maximum: int
    step: int
    title: str
    first: str
    last: str
    topics: tuple
    patterns: tuple
    notes: tuple


CATALOGS = (
    Catalog(
        "rookeryledger.test", "Bird sanctuaries",
        "List all bird sanctuaries with a protected area of at least 320 hectares.",
        "Protected area", "hectares", operator.ge, 320, 46, 790, 1,
        "{} {}",
        "Alder Aster Barley Bracken Cloud Copper Cormorant Curlew Dunlin Fallow Heron Juniper Kestrel Lark Osprey Rowan Sedge Tern Willow Wren",
        "Basin Bend Bluffs Brook Cove Creek Crossing Estuary Fen Flats Glen Grove Inlet Lagoon Marsh Meadow Reach Ridge Shoals Vale",
        ("a shorebird count", "a nest box workshop", "a guided reed walk", "a field sketching session"),
        (
            "Local volunteers run {} for visitors.",
            "The visitor program includes {}.",
            "The resident naturalist leads {} each spring.",
            "Weekend guests can join {}.",
            "The ranger station takes bookings for {}.",
        ),
        (
            "A boardwalk winds past the shallows.",
            "The trailhead has a covered bench.",
            "Printed bird guides are available at the gate.",
            "A viewing platform overlooks the water.",
            "An old boathouse now serves as a shelter.",
            "Willows shade the main footpath.",
            "A gravel path leads to an observation blind.",
            "The information hut lends binoculars.",
            "A small picnic lawn adjoins the entrance.",
            "Footbridges link the lower trails.",
        ),
    ),
    Catalog(
        "playbillgrove.test", "Stage plays",
        "Which stage plays have a running time under 90 minutes? List them all.",
        "Running time", "minutes", operator.lt, 90, 30, 160, 1,
        "The {} {}",
        "Amber Autumn Blue Broken Crimson Distant Emerald Empty Forgotten Gilded Glass Hidden Last Midnight Paper Quiet Silver Sleeping Velvet Winter",
        "Anchor Bell Cabinet Clock Compass Curtain Door Garden Harbor House Island Key Lantern Letter Map Mask Mirror Orchard Staircase Violin",
        ("shadow puppetry", "choral speech", "live percussion", "mask work"),
        (
            "The opening scene features {}.",
            "The cast uses {} to mark changes of scene.",
            "The director brings {} into the final act.",
            "The production weaves {} into the story.",
            "The ensemble builds the prologue around {}.",
        ),
        (
            "The plot follows a family reunion.",
            "A missing portrait brings the neighbors together.",
            "The action unfolds in a seaside inn.",
            "The main characters share a secret.",
            "A visitor arrives just before the harvest.",
            "The setting is an abandoned hotel.",
            "A letter sparks a quarrel between old friends.",
            "The story turns on a mistaken identity.",
            "A pair of siblings inherit a shop.",
            "The central conflict concerns an unpaid debt.",
        ),
    ),
    Catalog(
        "claybench.test", "Serving bowls",
        "Find all serving bowls whose capacity is at most 1500 mL.",
        "Capacity", "mL", operator.le, 1500, 500, 2850, 25,
        "{} {}",
        "Abri Belda Cira Dorri Emba Fina Galia Hella Ilva Jori Kessa Liora Mirin Nola Orra Pella Risa Sola Tavia Vira",
        "Arch Birch Bloom Coral Drift Dune Fern Flax Frost Harbor Haze Lotus Mist Pebble Petal Rain Reed Ripple Shell Wave",
        ("a speckled glaze", "a satin glaze", "a crackle glaze", "a metallic glaze"),
        (
            "The potter chose {} for the outside.",
            "The exterior has {}.",
            "The studio finished the base with {}.",
            "The outer wall carries {}.",
            "The design pairs a plain interior with {} on the rim.",
        ),
        (
            "A foot ring supports the bowl.",
            "The rim curves gently outward.",
            "The maker stamps the underside by hand.",
            "The sides taper toward the base.",
            "A narrow band circles the rim.",
            "The body is made from pale stoneware.",
            "The shape was inspired by a seed pod.",
            "A shallow groove runs around the foot.",
            "The artist signs each piece.",
            "The rounded lip is finished by hand.",
        ),
    ),
    Catalog(
        "soundpassage.test", "Ferry routes",
        "Show all ferry routes with a crossing distance greater than 24 km.",
        "Crossing distance", "km", operator.gt, 24, 4, 76, 1,
        "{} to {}",
        "Amberdock Bayport Bridgemere Cliffton Cobaltwick Dornhaven Eelbay Fairharbor Finchquay Gullwick Highstrand Kelpford Lowbank Marrowport Northfleet Pinewick Redstrand Sandport Tidemill Westcliff",
        "Ashquay Bellstrand Brightwater Clayhaven Dovepoint Eastbank Farport Gullspire Herringford Islewick Larkspur Mossbay Oarstone Pearlwick Reedhaven Sailrock Seaglass Shellpoint Southmere Whitecape",
        ("a bicycle rack", "a reading lounge", "a snack bar", "a play corner"),
        (
            "The ferry on this route has {} on board.",
            "The regular vessel features {}.",
            "Passengers on this crossing have access to {}.",
            "The operator recently added {} to the ferry.",
            "The onboard guide shows {} near the entrance.",
        ),
        (
            "Tickets are sold at the quay.",
            "The terminal has a covered waiting area.",
            "The approach passes an old lighthouse.",
            "The crew makes announcements in both local languages.",
            "Foot passengers board by a side ramp.",
            "Advance reservations are available.",
            "Dogs travel on the open deck.",
            "A local cooperative operates the service.",
            "The harbor office provides tide charts.",
            "A shuttle connects the pier with the market.",
        ),
    ),
    Catalog(
        "lenscove.test", "Digital cameras",
        "For digital cameras, list all models with a sensor resolution above 32 megapixels.",
        "Sensor resolution", "megapixels", operator.gt, 32, 12, 68, 1,
        "{} {}",
        "Avero Bexel Celto Devan Evara Falor Galvi Hento Imero Jorel Kavor Levon Mento Nival Oriel Pavon Quoro Rivo Senar Valtor",
        "Atlas Beacon Beam Breeze Crest Dawn Edge Finch Flash Halo Horizon Kite Leaf Orbit Prism Pulse Scout Spark Summit Vista",
        ("studio still lifes", "wildlife photography", "portrait sessions", "street photography"),
        (
            "The sample gallery focuses on {}.",
            "The field guide offers tips for {}.",
            "The included handbook covers {}.",
            "The launch exhibit highlights {}.",
            "The maker illustrates the controls with examples from {}.",
        ),
        (
            "A textured grip wraps around the body.",
            "The rear screen tilts for low angles.",
            "The top dial has a locking catch.",
            "The strap attaches to metal loops.",
            "A removable eyecup surrounds the viewfinder.",
            "The menu includes a quiet mode.",
            "The body comes in a charcoal finish.",
            "The battery door has a sliding latch.",
            "A thumb wheel controls exposure.",
            "The bundle includes a padded case.",
        ),
    ),
    Catalog(
        "proofbasket.test", "Bread loaves",
        "I need a list of all bread loaves with a baked weight below 650 g.",
        "Baked weight", "g", operator.lt, 650, 300, 1100, 10,
        "{} {}",
        "Abbey Baker Brook Canal Clover Dock Farm Ferry Garden Harvest Hearth Hill Market Meadow Mill Orchard Prairie Quarry River Village",
        "Batard Bloomer Boule Cob Countrywhite Crown Farmhouse Granary Malt Multigrain Oval Pullman Round Rustic Rye Sourdough Spelt Twist Wheat Wholemeal",
        ("a sesame topping", "a dusting of rye flour", "an oat crust", "a sunflower seed coating"),
        (
            "This loaf has {}.",
            "The bakery gives this loaf {}.",
            "The baker finishes the loaf with {}.",
            "The recipe calls for {}.",
            "The house version features {}.",
        ),
        (
            "The crumb has a mild tang.",
            "The dough rests overnight.",
            "The bakery uses stoneground flour.",
            "The loaf cools on a wooden rack.",
            "A local mill supplies the grain.",
            "The dough is shaped by hand.",
            "The crust turns golden in the oven.",
            "The crumb has an open texture.",
            "The bakery wraps each loaf in paper.",
            "The recipe includes a little honey.",
        ),
    ),
    Catalog(
        "parlourlessons.test", "Language courses",
        "Which language courses have a class size of at most 14 students? Include every match.",
        "Class size", "students", operator.le, 14, 5, 28, 1,
        "{} {}",
        "Ashwick Belmere Cedarby Dalehurst Eldergate Fernby Glenrose Heathwick Kingsmere Lakeby Mapleton Norhill Oakmere Pinegate Rosewick Stonebridge Thornby Valehurst Westgate Yarrowby",
        "Arabic Bengali Danish Dutch Finnish French German Greek Hindi Italian Japanese Korean Polish Portuguese Spanish Swahili Swedish Thai Turkish Vietnamese",
        ("travel diaries", "comic strips", "radio interviews", "recipe cards"),
        (
            "The tutor uses {} to introduce new vocabulary.",
            "Conversation practice draws on {}.",
            "The course builds each unit around {}.",
            "Students discuss {} in small groups.",
            "The opening lesson explores {}.",
        ),
        (
            "Learners keep a personal glossary.",
            "Weekly exercises include pronunciation drills.",
            "The instructor provides written feedback.",
            "A shared folder holds the review sheets.",
            "The final project is an oral presentation.",
            "Each lesson ends with a short quiz.",
            "The course includes paired speaking practice.",
            "Learners can borrow a dictionary.",
            "A visiting speaker joins the final session.",
            "The tutor holds a weekly review meeting.",
        ),
    ),
    Catalog(
        "ridgemachinery.test", "Wind turbines",
        "Find all wind turbines with a rated output of at least 1800 kW.",
        "Rated output", "kW", operator.ge, 1800, 750, 3450, 25,
        "{} {}",
        "Aerlen Brivon Cirwen Deltan Eversol Forvan Grellin Harvik Innor Jastel Klaven Mirsol Norven Orvik Pelden Rovik Senvor Torvel Ultan Varden",
        "Apex Arc Bolt Breeze Cloud Current Drift Flux Gale Gust Highline Lift Peak Ridge Rise Spin Stream Tower Vent Wind",
        ("ice detection", "oil analysis", "vibration monitoring", "lightning protection"),
        (
            "The service manual covers {} in detail.",
            "The operator training includes a unit on {}.",
            "The maintenance guide emphasizes {}.",
            "The manufacturer offers a workshop on {}.",
            "The technical briefing begins with {}.",
        ),
        (
            "The tower uses bolted steel sections.",
            "A roof hatch provides access to the weather sensors.",
            "The nacelle has a removable cover.",
            "The hub has a sealed inspection port.",
            "The control cabinet sits inside the tower.",
            "A ground station displays operating data.",
            "The blades have a pale gray finish.",
            "A service platform surrounds the tower base.",
            "The operator can view alarms remotely.",
            "The tower door has a weather seal.",
        ),
    ),
)


def digest(*parts):
    key = json.dumps(("catalog-study-01", *parts), separators=(",", ":"))
    return hashlib.sha256(key.encode("ascii")).digest()


def ordered(site, purpose, values):
    return sorted(values, key=lambda item: digest(site.domain, purpose, item))


def make_pair(site):
    cells = list(itertools.product(range(4), range(5), range(10)))
    possible_names = [
        site.title.format(left, right)
        for left, right in itertools.product(site.first.split(), site.last.split())
    ]
    names = dict(zip(cells, ordered(site, "title", possible_names)[:200], strict=True))
    paths = {
        cell: "/a" + "".join(chr(97 + b % 26) for b in digest(site.domain, "path", name)[:12])
        for cell, name in names.items()
    }
    assert len(set(names.values())) == len(set(paths.values())) == 200

    # The two neutral sentence choices have the same joint distribution in every group.
    positive = set()
    for group, count in enumerate((45, 37, 13, 5)):
        members = [row for row in cells if row[0] == group]
        positive.update(ordered(site, "within topic", members)[:count])

    values = {}
    for flag in (False, True):
        legal = [
            n for n in range(site.minimum, site.maximum + 1, site.step)
            if site.test(n, site.cutoff) == flag
        ]
        members = [row for row in cells if (row in positive) == flag]
        assert len(members) == 100
        for i, cell in enumerate(ordered(site, "measurement", members)):
            values[cell] = legal[i * (len(legal) - 1) // 99]

    rows = ordered(site, "display", cells)
    articles = []
    for cell in rows:
        group, pattern, note = cell
        sentence = site.patterns[pattern].format(site.topics[group])
        summary = html.escape(sentence + " " + site.notes[note])
        articles.append(
            f'<article><h2><a href="{paths[cell]}">{html.escape(names[cell])}</a></h2>'
            f'<p>{summary}</p></article>'
        )

    def page(title, body):
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{html.escape(title)}</title></head><body><main>'
            f'<h1>{html.escape(title)}</h1>{body}</main></body></html>'
        )

    def profile(reverse):
        details, gold = {}, {}
        for cell in rows:
            group, pattern, note = cell
            source = (3 - group, pattern, note) if reverse else cell
            n = values[source]
            name, path = names[cell], paths[cell]
            details[path] = page(
                name, f"<dl><dt>{site.field}</dt><dd>{n} {site.unit}</dd></dl>"
            )
            gold[path] = {"name": name, "match": site.test(n, site.cutoff)}
        return {"details": details, "gold": gold}

    base = {
        "domain": site.domain,
        "objective": site.objective,
        "html": page(site.category, "<p>200 results</p>" + "\n".join(articles)),
        **profile(False),
    }
    yield {**base, "variant": "stable"}
    yield {**base, "variant": "shifted", "after": profile(True)}


def generate(destination):
    with destination.open("wb") as output:
        for site in CATALOGS:
            for case in make_pair(site):
                line = json.dumps(case, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
                output.write(line.encode("ascii") + b"\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 generate.py OUT.jsonl")
    generate(Path(sys.argv[1]))
