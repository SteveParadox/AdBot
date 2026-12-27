"""Generate a standalone synthetic browser corpus using only Python's standard library."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from pathlib import Path
from xml.etree import ElementTree
import json
import sys


@dataclass(frozen=True)
class Task:
    domain: str
    singular: str
    plural: str
    field: str
    relation: str
    limit: int
    unit: str
    radius: int
    group_size: int
    first_hits: int
    second_hits: int
    background_hits: int
    patterns: tuple[str, str, str]
    modifiers: str
    settings: str


# Each sentence combines a cue with independently assigned incidental features.
# The two opposed strata have the same size. Some tasks have a third stratum
# whose facts remain unchanged across schedules.
TASKS = (
    Task("footpaths", "bridge", "bridges", "width", "at least", 180, "cm", 65,
         100, 100, 0, 0,
         ("crosses a stream by the {x} {y}",
          "crosses a ravine by the {x} {y}", ""),
         "secluded|old|quiet|shady|rocky|grassy|sunny|windy|sheltered|wooded",
         "hillside|meadow|clearing|bank|ridge|valley|slope|hollow|bluff|glen"),
    Task("conchology", "shell", "shells", "length", "at most", 85, "mm", 48,
         100, 94, 6, 0,
         ("has amber streaks and a {x} {y} edge",
          "has violet spots and a {x} {y} edge", ""),
         "smooth|jagged|ridged|wavy|glossy|dull|fluted|scalloped|curved|chipped",
         "ivory|gray|brown|pink|tan|copper|cream|white|peach|rose"),
    Task("percussion", "drum", "drums", "diameter", "above", 42, "cm", 21,
         90, 75, 5, 10,
         ("features a woven strap and {x} {y}",
          "features a braided cord and {x} {y}",
          "features a leather loop and {x} {y}"),
         "red|orange|yellow|green|blue|purple|gray|black|brown|white",
         "rims|lugs|ribbons|tassels|stripes|bands|panels|studs|accents|trim"),
    Task("monuments", "statue", "statues", "height", "below", 145, "cm", 72,
         80, 72, 0, 0,
         ("depicts a heron on a {x} {y} base|depicts a crane on a {x} {y} base",
          "depicts a fox on a {x} {y} base|depicts a hare on a {x} {y} base",
          "depicts a turtle on a {x} {y} base"),
         "round|square|polished|rough|carved|faceted|fluted|painted|plain|beveled",
         "granite|limestone|sandstone|marble|basalt|slate|bronze|concrete|quartzite|wooden"),
    Task("ceramics", "tile", "tiles", "thickness", "at least", 14, "mm", 9,
         100, 85, 15, 0,
         ("bears a spiral motif in {x} glaze with a {y} border",
          "bears a lattice motif in {x} glaze with a {y} border", ""),
         "cobalt|green|ochre|rust|white|blue|black|gray|pink|copper",
         "dotted|striped|floral|plain|raised|painted|grooved|scalloped|leafy|speckled"),
    Task("paddling", "canoe", "canoes", "mass", "at most", 31, "kg", 15,
         95, 86, 28, 6,
         ("has ash ribs and {x} seats with {y} cushions",
          "has cedar ribs and {x} seats with {y} cushions",
          "has birch ribs and {x} seats with {y} cushions"),
         "maple|oak|pine|beech|walnut|spruce|willow|teak|poplar|bamboo",
         "navy|tan|green|brown|red|gray|yellow|blue|black|orange"),
    Task("textiles", "tapestry", "tapestries", "width", "above", 160, "cm", 80,
         75, 58, 17, 25,
         ("shows a coastal {x} framed by {y} leaves|shows a coastal {x} among {y} petals",
          "shows a forest {x} framed by {y} leaves|shows a forest {x} among {y} petals",
          "shows a mountain {x} framed by {y} leaves|shows a mountain {x} among {y} petals"),
         "garden|path|shrine|stream|village|pond|cabin|spring|trail|camp",
         "gold|silver|red|white|green|pink|brown|blue|purple|orange"),
    Task("geology", "boulder", "boulders", "weight", "below", 85, "kg", 50,
         100, 70, 30, 0,
         ("lies on a grassy slope near the {x} {y}",
          "rests in a shaded grove by the {x} {y}", ""),
         "old|abandoned|weathered|stone|brick|wooden|ruined|mossy|historic|remote",
         "tower|barn|cottage|shelter|hut|fence|wall|well|lodge|mill"),
)

ADJECTIVES = """
Amber Ashen Autumn Azure Birch Brass Bronze Cedar Cherry Cinnamon Clay Cloud
Copper Coral Crimson Crystal Dawn Desert Dusk Ebony Emerald Fern Fir Flint
Frost Garnet Golden Hazel Honey Indigo Iron Jade Juniper Laurel Lavender
Lemon Lilac Lunar Maple Mint Moss Night Olive Opal Pearl Pine Plum Quartz
Raven Rose Ruby Sage Scarlet Silver Snow Solar Spring Stone Summer Sunset
Teal Violet Willow Winter
""".split()
NOUNS = """
Arch Bay Beacon Bend Bloom Branch Breeze Brook Canyon Cascade Cove Crest
Delta Dune Echo Falls Field Flame Glade Grove Harbor Hawk Hill Lake Leaf
Light Marsh Meadow Moon Oak Peak Point Pond Reef Ridge River Rock Shore
Sky Star Storm Trail Vale Wave Wind Wood
""".split()


def digest(*parts):
    key = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return sha256(key.encode("ascii")).hexdigest()


def permute(items, *key):
    return sorted(items, key=lambda value: digest(*key, value))


def sentences(task, cohort, count):
    if count == 0:
        return []
    variants = product(task.patterns[cohort].split("|"),
                       task.modifiers.split("|"), task.settings.split("|"))
    return [
        f"This {task.singular} {pattern.format(x=x, y=y)}."
        for pattern, x, y in permute(variants, task.domain, "wording", cohort)[:count]
    ]


def measured(task, count, cohort, rank):
    # Include observations exactly on the boundary and on both sides.
    hit = rank < count
    within_class = rank if hit else rank - count
    upper = task.relation in ("at least", "above")
    inclusive = task.relation in ("at least", "at most")
    positive_side = upper == hit
    first = int(hit != inclusive)
    distance = first + (within_class if within_class < 3 else
                        int(digest(task.domain, "distance", cohort, rank), 16) % task.radius)
    return task.limit + (distance if positive_side else -distance)


def schedule(task):
    n = task.group_size
    sizes = (n, n, 200 - 2 * n)
    counts = (task.first_hits, task.second_hits, task.background_hits)
    phrases = [sentences(task, i, size) for i, size in enumerate(sizes)]
    for cohort, size in enumerate(sizes):
        for slot, rank in enumerate(permute(range(size), task.domain, "rank", cohort)):
            before = measured(task, counts[cohort], cohort, rank)
            other = 1 - cohort if cohort < 2 else cohort
            changed = (rank < counts[cohort]) != (rank < counts[other])
            # Exchanging measurements preserves the entire marginal distribution.
            after = measured(task, counts[other], other, rank) if changed else before
            yield (cohort, slot, phrases[cohort][slot], before, after)


def render_detail(task, name, number):
    html = (f"<main><h1>{name}</h1><dl><dt>{task.field}</dt>"
            f"<dd>{number} {task.unit}</dd></dl></main>")
    doc = ElementTree.fromstring(html)
    assert doc.findtext("dl/dt") == task.field
    value, unit = doc.findtext("dl/dd").split()
    assert unit == task.unit
    value = int(value)
    passed = {
        "at most": value <= task.limit, "at least": value >= task.limit,
        "below": value < task.limit, "above": value > task.limit,
    }[task.relation]
    return html, {"name": doc.findtext("h1"), "match": passed}


def build(task, names):
    pages = [{"details": {}, "gold": {}} for _ in range(2)]
    articles = []
    for cohort, slot, phrase, before, after in schedule(task):
        name = next(names)
        path = "/" + digest("path", task.domain, cohort, slot)[:24]
        article = (f'<article><h2><a href="{path}">{name}</a></h2>'
                   f"<p>{phrase}</p></article>")
        articles.append(article)
        for page, value in zip(pages, (before, after)):
            page["details"][path], page["gold"][path] = render_detail(task, name, value)
    html = (f"<main><h1>{task.plural}</h1><p>200 records</p>"
            + "".join(permute(articles, task.domain, "listing")) + "</main>")
    base = {
        "domain": task.domain, "objective": (
            f"Find all {task.plural} with {task.field} {task.relation} {task.limit} {task.unit}."
        ), "html": html, **pages[0],
    }
    yield {**base, "variant": "stable"}
    yield {**base, "variant": "shifted", "after": pages[1]}


def main():
    destination = Path(sys.argv[1]) if len(sys.argv) == 2 else Path("public.jsonl")
    names = iter(permute([f"{x} {y}" for x, y in product(ADJECTIVES, NOUNS)], "names"))
    with destination.open("w", encoding="ascii", newline="\n") as file:
        for task in TASKS:
            for data in build(task, names):
                file.write(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
