#!/usr/bin/env python3
"""Independently inspect visible text, labels, counterfactuals and file commitments."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


GENERATOR_SHA256 = "91c2dc4ca3035250398258f24c9489993831b0b7ddd3099e356d2f162202bdb8"
PANEL_SHA256 = "fb7c6b3bcdefed90e599efffc42a753443c9fc5a7716d1a4bc7aee38c3305779"

# This manifest is independent of the generator. The cues are ordered by the
# expected initial number of hits. The comparison itself comes from the prompt.
MANIFEST = {
    "rookeryledger.test": (
        "Bird sanctuaries", "Protected area", "hectares",
        ("a shorebird count", "a nest box workshop", "a guided reed walk", "a field sketching session"),
    ),
    "playbillgrove.test": (
        "Stage plays", "Running time", "minutes",
        ("shadow puppetry", "choral speech", "live percussion", "mask work"),
    ),
    "claybench.test": (
        "Serving bowls", "Capacity", "mL",
        ("a speckled glaze", "a satin glaze", "a crackle glaze", "a metallic glaze"),
    ),
    "soundpassage.test": (
        "Ferry routes", "Crossing distance", "km",
        ("a bicycle rack", "a reading lounge", "a snack bar", "a play corner"),
    ),
    "lenscove.test": (
        "Digital cameras", "Sensor resolution", "megapixels",
        ("studio still lifes", "wildlife photography", "portrait sessions", "street photography"),
    ),
    "proofbasket.test": (
        "Bread loaves", "Baked weight", "g",
        ("a sesame topping", "a dusting of rye flour", "an oat crust", "a sunflower seed coating"),
    ),
    "parlourlessons.test": (
        "Language courses", "Class size", "students",
        ("travel diaries", "comic strips", "radio interviews", "recipe cards"),
    ),
    "ridgemachinery.test": (
        "Wind turbines", "Rated output", "kW",
        ("ice detection", "oil analysis", "vibration monitoring", "lightning protection"),
    ),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate object key")
    return result


def parse_objective(text, category, field, unit):
    require(category.lower() in text.lower(), "category missing from objective")
    require(re.search(r"\b(all|every)\b", text.lower()), "missing exhaustive scope")
    require(len(re.findall(r"\d+", text)) == 1, "expected exactly one comparison value")
    expression = (
        re.escape(field.lower()) + r" (?:of |is )?"
        r"(at least|at most|greater than|under|above|below) ([1-9][0-9]*) "
        + re.escape(unit) + r"\b"
    )
    parsed = re.search(expression, text)
    require(parsed, "objective does not specify a supported comparison and literal field")
    return parsed.group(1), int(parsed.group(2))


def qualifies(value, rule):
    phrase, boundary = rule
    if phrase == "at least":
        return value >= boundary
    if phrase == "at most":
        return value <= boundary
    if phrase in ("greater than", "above"):
        return value > boundary
    require(phrase in ("under", "below"), "unknown rule")
    return value < boundary


def visible(source):
    # These pages are a strict HTML subset. Normalize the single void tag so
    # the standard XML tree parser also detects unbalanced nesting.
    require(source.startswith("<!doctype html>"), "missing doctype")
    xml = source.removeprefix("<!doctype html>").replace(
        '<meta charset="utf-8">', '<meta charset="utf-8"/>'
    )
    root = ET.fromstring(xml)
    require(root.tag == "html" and root.attrib == {"lang": "en"}, "page root")
    require([node.tag for node in root] == ["head", "body"], "page layout")
    head, body = root
    require([node.tag for node in head] == ["meta", "title"], "head layout")
    require(head[0].attrib == {"charset": "utf-8"}, "document encoding")
    require([node.tag for node in body] == ["main"], "body layout")
    for node in root.iter():
        if node.tag not in ("html", "meta", "a"):
            require(not node.attrib, "unexpected attributes")
        if node.tag in ("h1", "title", "p", "a", "dt", "dd"):
            require(len(node) == 0 and (node.text or "").strip(), "empty or nested text")
        else:
            require(not (node.text or "").strip(), "unaccounted body text")
        require(not (node.tail or "").strip(), "unaccounted adjacent text")
    main = body[0]
    require(main[0].tag == "h1" and main[0].text == head[1].text, "heading mismatch")
    return main


@dataclass(frozen=True)
class Item:
    name: str
    group: int
    skeleton: str


def read_index(case, category, topics):
    main = visible(case["html"])
    require(main[0].text == category, "category heading")
    require(main[1].tag == "p" and main[1].text == "200 results", "visible total")
    require(len(main) == 202, "article count")
    index = {}
    for article in main[2:]:
        require(article.tag == "article", "non-article")
        require([node.tag for node in article] == ["h2", "p"], "article structure")
        heading, paragraph = article
        require([node.tag for node in heading] == ["a"], "one heading link required")
        link = heading[0]
        require(set(link.attrib) == {"href"}, "link attributes")
        path, name, text = link.attrib["href"], link.text, paragraph.text
        require(re.fullmatch(r"/[a-z]+", path) and path not in index, "local unique path")
        require(not re.search(r"\d", name + text), "numeric leakage on index")
        require(len(text.split()) >= 10, "summary too short")
        cues = [cue for cue in topics if cue in text]
        require(len(cues) == 1 and text.count(cues[0]) == 1, "unidentifiable prose group")
        index[path] = Item(name, topics.index(cues[0]), text.replace(cues[0], "_"))
    require(len({item.name for item in index.values()}) == 200, "duplicate name")
    require(len(set((x.group, x.skeleton) for x in index.values())) == 200, "duplicate prose")
    require(len({x.skeleton for x in index.values()}) == 50, "unbalanced prose templates")
    require(Counter(x.group for x in index.values()) == dict.fromkeys(range(4), 50),
            "unequal group sizes")
    return index


def read_profile(profile, index, field, unit, rule):
    require(set(profile["details"]) == set(index) == set(profile["gold"]), "incomplete coverage")
    readings = {}
    for path, item in index.items():
        content = visible(profile["details"][path])
        require(content[0].text == item.name, "detail name does not match index")
        require(len(content) == 2 and content[1].tag == "dl", "one definition list required")
        definitions = content[1]
        require([x.tag for x in definitions] == ["dt", "dd"], "one field pair required")
        require(definitions[0].text == field, "unexpected literal field")
        value = re.fullmatch(r"([1-9][0-9]*) " + re.escape(unit), definitions[1].text)
        require(value, "measurement or unit mismatch")
        n = int(value.group(1))
        label = qualifies(n, rule)
        rec = profile["gold"][path]
        require(set(rec) == {"name", "match"} and rec["name"] == item.name
                and rec["match"] is label, "incorrect label or name")
        readings[path] = (n, label)
    require(sum(flag for _, flag in readings.values()) == 100, "class balance")
    require(any(n == rule[1] for n, _ in readings.values()), "missing boundary")
    return readings


def compare(index, before, after):
    require(Counter(before.values()) == Counter(after.values()), "measurement distribution")
    slots = {(item.group, item.skeleton): path for path, item in index.items()}
    for path, item in index.items():
        donor = slots[(3 - item.group, item.skeleton)]
        require(before[donor] == after[path], "incorrect measurement permutation")
    for readings, target in ((before, [45, 37, 13, 5]), (after, [5, 13, 37, 45])):
        counts = Counter(index[p].group for p, (_, hit) in readings.items() if hit)
        require([counts[i] for i in range(4)] == target, "prose association")


def check_schedule(paths, initial, later, shifted):
    # The fixture contains full snapshots, not an HTTP server. Simulate first
    # observations including duplicates and the index around the change point.
    observed = {}
    events = ["/"] + paths[:9] * 2 + ["/", paths[9], paths[2], "/"] + paths[10:] + paths
    for path in events:
        if path == "/" or path in observed:
            continue
        use_later = shifted and len(observed) >= 10
        observed[path] = (use_later, (later if use_later else initial)[path])
    expected = [(False, initial[p]) for p in paths[:10]]
    expected.extend((shifted, (later if shifted else initial)[p]) for p in paths[10:])
    require(list(observed) == paths and list(observed.values()) == expected, "first-read schedule")
    return sum(changed for changed, _ in observed.values())


def inspect(filename):
    raw = filename.read_bytes()
    require(raw.endswith(b"\n") and b"\r" not in raw, "line endings")
    lines = raw.splitlines()
    require(len(lines) == 16, "trial count")
    trials = [json.loads(row, object_pairs_hook=unique_keys) for row in lines]
    common = {"domain", "objective", "html", "details", "gold"}
    names, domains = set(), set()
    stats = Counter()
    for i in range(0, len(trials), 2):
        stable, shifted = trials[i:i + 2]
        require(set(stable) == common | {"variant"} and stable["variant"] == "stable", "stable case")
        require(set(shifted) == common | {"variant", "after"} and shifted["variant"] == "shifted",
                "shifted case")
        require(set(shifted["after"]) == {"details", "gold"}, "after schema")
        require(all(stable[k] == shifted[k] for k in common), "inconsistent starting conditions")
        domain = stable["domain"]
        require(domain in MANIFEST and domain not in domains and domain.endswith(".test"), "domain")
        domains.add(domain)
        category, field, unit, topics = MANIFEST[domain]
        rule = parse_objective(stable["objective"], category, field, unit)
        index = read_index(stable, category, topics)
        require(index == read_index(shifted, category, topics), "index mismatch")
        names.update(row.name for row in index.values())
        before = read_profile(stable, index, field, unit, rule)
        require(before == read_profile(shifted, index, field, unit, rule), "profile mismatch")
        after = read_profile(shifted["after"], index, field, unit, rule)
        compare(index, before, after)
        stats["measurement_changes"] += sum(before[p][0] != after[p][0] for p in index)
        stats["label_changes"] += sum(before[p][1] != after[p][1] for p in index)
        stats["boundary_labels_checked"] += sum(n == rule[1] for n, _ in before.values()) * 3
        for order in (list(index), list(reversed(index)), sorted(index)):
            require(check_schedule(order, before, after, False) == 0, "stable switch")
            require(check_schedule(order, before, after, True) == 190, "shifted switch")
            stats["schedule_checks"] += 2

    require(domains == set(MANIFEST) and len(names) == 1600, "panel coverage")
    source = Path(__file__).with_name("generate.py")
    require(sha256(source.read_bytes()).hexdigest() == GENERATOR_SHA256, "generator commitment")
    require(sha256(raw).hexdigest() == PANEL_SHA256, "panel commitment")
    return dict(stats, pairs=len(domains), trials=len(trials), distinct_names=len(names),
                labels_checked=len(names) * 3, hits_per_snapshot=100,
                generator_sha256=GENERATOR_SHA256, panel_sha256=PANEL_SHA256)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 audit.py OUT.jsonl")
    print(json.dumps(inspect(Path(sys.argv[1])), sort_keys=True))
