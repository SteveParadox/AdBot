#!/usr/bin/env python3
"""Audit the panel directly from its JSON, English instructions and HTML."""

import argparse
from collections import Counter
from html.parser import HTMLParser
from itertools import combinations, product
import json
from pathlib import Path
import re
from xml.etree.ElementTree import TreeBuilder


# Independent readings of the singular category labels and measurement fields.
CATEGORIES = {
    "obsidian cores": ("obsidian core", "mass"),
    "hydraulic ram pumps": ("hydraulic ram pump", "drive pipe length"),
    "bee skeps": ("bee skep", "entrance width"),
    "meridian circles": ("meridian circle", "focal length"),
    "madder dye vats": ("madder dye vat", "bath temperature"),
    "ice caves": ("ice cave", "vertical extent"),
    "bat detectors": ("bat detector", "sampling rate"),
    "marlinspikes": ("marlinspike", "shaft length"),
    "cider presses": ("cider press", "basket capacity"),
    "nautilus shells": ("nautilus shell", "shell diameter"),
    "bobbin lace pillows": ("bobbin lace pillow", "working diameter"),
    "ocean-bottom seismometers": ("ocean-bottom seismometer", "deployment depth"),
    "chain ferries": ("chain ferry", "crossing distance"),
    "glass retorts": ("glass retort", "bulb volume"),
    "falconry hoods": ("falconry hood", "hood mass"),
    "vacuum kilns": ("vacuum kiln", "chamber pressure"),
    "glass harmonicas": ("glass harmonica", "spindle speed"),
    "peat augers": ("peat auger", "sampling depth"),
    "optical attenuators": ("optical attenuator", "insertion loss"),
    "laid paper samples": ("laid paper sample", "chain line spacing"),
    "raku tea bowls": ("raku tea bowl", "rim diameter"),
    "tethered aerostats": ("tethered aerostat", "operating altitude"),
    "bamboo fly rods": ("bamboo fly rod", "grip length"),
    "lantern clocks": ("lantern clock", "running time"),
}

GROUPS = ("stable", "changed", "neutral")
ROLES = ("source", "current")


def check(ok, what):
    if not ok:
        raise ValueError(what)


def unique_object(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "Repeated JSON key")
    return obj


class StaticHTML(HTMLParser):
    """Build a tree while rejecting malformed tags and active markup."""

    def __init__(self):
        super().__init__()
        self.tags = []
        self.tree = TreeBuilder()

    def handle_starttag(self, tag, attrs):
        expected = {"html": [("lang", "en")], "meta": [("charset", "utf-8")]}
        if tag == "a":
            check(len(attrs) == 1 and attrs[0][0] == "href", "Link attributes")
        else:
            check(attrs == expected.get(tag, []), "Unexpected HTML attributes")
        self.tree.start(tag, dict(attrs))
        if tag in ("meta", "hr"):
            self.tree.end(tag)
        else:
            self.tags.append(tag)

    def handle_endtag(self, tag):
        check(self.tags and self.tags.pop() == tag, "Mismatched closing tag")
        self.tree.end(tag)

    def handle_data(self, data):
        if data.strip():
            check(self.tags and self.tags[-1] in ("title", "h1", "a", "p", "h3", "li", "dt", "dd"),
                  "Unexpected text")
            self.tree.data(data)


def tags(node):
    return tuple(c.tag for c in node)


def plain(node):
    check(len(node) == 0 and node.text and node.text.strip() == node.text, "Expected plain text")
    return node.text


def document(html):
    prefix = "<!doctype html>\n"
    check(html.startswith(prefix), "Missing doctype")
    body = html[len(prefix):]
    check("<!" not in body and "<?" not in body, "Unexpected markup")
    parser = StaticHTML()
    parser.feed(body)
    parser.close()
    check(not parser.tags, "Unclosed tag")
    root = parser.tree.close()
    check(root.tag == "html" and tags(root) == ("head", "body"), "Document root")
    head, body = root
    check(tags(head) == ("meta", "title"), "Document head")
    title = plain(head[1])
    if tags(body) == ("header", "main"):
        header, main = body
        check(tags(header) == ("h1",), "Page header")
        heading, contents = header[0], list(main)
    else:
        check(tags(body) == ("main",) and len(body[0]) >= 2, "Page layout")
        heading, *contents = body[0]
        if heading.tag == "header":
            check(tags(heading) == ("h1",), "Page heading")
            heading = heading[0]
    check(heading.tag == "h1" and plain(heading) == title, "Heading and title")
    return title, contents


def read_objective(text, role, category, field):
    count = "all" if role == "source" else "exactly three"
    request = r"(?:Find|List|Give me|I need) the names of "
    subject = re.escape(f"{count} {category}")
    attribute = re.escape(field)
    test = rf"(?: with an? {attribute} of | whose {attribute} is )"
    threshold = r"(at least|at most) ([1-9][0-9]*) ([A-Za-z ]+)\."
    parsed = re.fullmatch(request + subject + test + threshold, text)
    check(parsed, f"Unexpected objective {text!r}")
    comparison, number, unit = parsed.groups()
    return comparison, int(number), unit


def read_index_entry(article, singular):
    check(tags(article) in {
        ("h2", "p"), ("header", "p"), ("h2", "p", "section"), ("header", "p", "section")
    }, "Article structure")
    heading = article[0]
    if heading.tag == "header":
        check(tags(heading) == ("h2",), "Article header")
        heading = heading[0]
    check(tags(heading) == ("a",), "Article name link")
    name = plain(heading[0])
    path = heading[0].get("href")
    check(re.fullmatch(r"[A-Z][a-z]+", name), "Item name")
    check(re.fullmatch(r"/[a-z]{20}", path), "Opaque link")
    paragraph = plain(article[1])
    check(re.fullmatch(r"[A-Za-z .-]+", paragraph), "Unexpected paragraph text")
    check(paragraph.endswith(".") and paragraph.count(".") == 2, "Expected two sentences")
    sentences = paragraph[:-1].split(". ")
    check(len(sentences) == 2, "Sentence separator")
    membership = [i for i, s in enumerate(sentences) if name in s]
    check(len(membership) == 1, "Missing item reference")
    at = membership[0]
    article_word = "an" if singular[0] in "aeiou" else "a"
    check(sentences[at] in {
        f"{name} is {article_word} {singular}",
        f"{name} is {article_word} {singular} in this collection",
        f"This {singular} is called {name}",
    }, "Missing membership assertion")
    cue = sentences[1 - at]
    extras = ()
    if len(article) == 3:
        section = article[2]
        check(tags(section) == ("h3", "ul"), "Subordinate list heading")
        heading, phrases = section
        check(2 <= len(phrases) <= 4 and set(tags(phrases)) == {"li"}, "List size")
        extras = (plain(heading), *(plain(phrase) for phrase in phrases))
        check(all(re.fullmatch(r"[A-Z][a-z]+(?: [a-z]+){0,3}", x) for x in extras),
              "Unexpected text in list")
    return path, name, cue, (at, sentences[at].replace(name, "#"), extras)


def read_detail(html, name, field, unit):
    title, contents = document(html)
    check(title == name, "Detail item name")
    check(len(contents) == 1 and contents[0].tag == "dl", "Detail list")
    dl = contents[0]
    check(tags(dl) == ("dt", "dd") and plain(dl[0]) == field, "Measurement label")
    match = re.fullmatch(r"([1-9][0-9]*) " + re.escape(unit), plain(dl[1]))
    check(match, "Measurement amount or unit")
    return int(match.group(1))


def audit_catalog(obj, role, seen):
    check(set(obj) == {"domain", "objective", "html", "details", "gold"}, "Inventory keys")
    host = obj["domain"]
    check(re.fullmatch(r"[a-z]+(?:-[a-z]+)*\.invalid", host), "Invalid fictional domain")
    check(host not in seen["domains"], "Repeated domain")
    seen["domains"].add(host)
    heading, body = document(obj["html"])
    category = heading.lower()
    check(category in CATEGORIES and category not in seen["categories"], "Category")
    seen["categories"].add(category)
    singular, field = CATEGORIES[category]
    check(field not in seen["fields"], "Repeated measurement field")
    seen["fields"].add(field)
    comparator, threshold, unit = read_objective(obj["objective"], role, category, field)
    shape = [item.tag for item in body]
    check(shape in (["article"] * 12, ["article", "hr"] * 11 + ["article"]), "Index layout")
    entries = [read_index_entry(node, singular) for node in body if node.tag == "article"]
    paths = {e[0] for e in entries}
    check(len(paths) == 12 and paths == set(obj["details"]) == set(obj["gold"]), "Path coverage")
    check(paths.isdisjoint(seen["paths"]), "Repeated path")
    seen["paths"].update(paths)
    check(len({e[3] for e in entries}) == 1, "Unexpected change to article template or lists")
    has_list = bool(entries[0][3][-1])
    values, labels, cues = [], [], []
    for path, name, cue, _ in entries:
        check(name.lower() not in seen["names"], "Repeated name")
        seen["names"].add(name.lower())
        amount = read_detail(obj["details"][path], name, field, unit)
        eligible = amount >= threshold if comparator == "at least" else amount <= threshold
        record = obj["gold"][path]
        check(set(record) == {"name", "match"} and record["name"] == name
              and record["match"] is eligible, f"Incorrect gold for {name}")
        values.append(amount)
        labels.append(eligible)
        cues.append(cue)
    check(len(set(values)) == 12 and values.count(threshold) == 1, "Boundary coverage")
    check(all(sum(labels[i:i + 4]) == 2 for i in (0, 4, 8)), "Block match counts")
    check(sorted(Counter(cues).values()) == [6, 6], "Cue frequencies")
    return comparator, unit, has_list, labels, cues


def audit_transfer(group, source, current):
    comparator, unit, listed, labels, cues = source
    other_cmp, other_unit, other_listed, other_labels, other_cues = current
    check(comparator == other_cmp and unit != other_unit, "Pair measurement design")
    check(listed == other_listed, "Pair list design")
    check(set(cues) == set(other_cues), "Cues differ between catalogs")
    yes = {c for c, label in zip(cues, labels) if label}
    no = {c for c, label in zip(cues, labels) if not label}
    check(len(yes) == len(no) == 1 and yes.isdisjoint(no), "Source association")
    for i in (0, 4, 8):
        observations = [(cue in yes, hit) for cue, hit in
                        zip(other_cues[i:i + 4], other_labels[i:i + 4])]
        if group == "neutral":
            check(set(observations) == set(product((True, False), repeat=2)),
                  "Neutral block is associated")
        else:
            reversed_cue = group == "changed" and i >= 4
            check(all((predicts != actual) == reversed_cue for predicts, actual in observations),
                  "Incorrect current association")
    return group, comparator, listed


def audit(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    check(len(lines) == 12, "Expected twelve pairs")
    seen = {k: set() for k in ("domains", "categories", "fields", "paths", "names")}
    designs = Counter()
    positions = {(role, block): Counter() for role in ROLES for block in range(3)}
    cue_types = set()
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_object)
            check(set(row) == {"source", "current", "group"} and row["group"] in GROUPS, "Row keys")
            catalogs = []
            for role in ROLES:
                catalog = audit_catalog(row[role], role, seen)
                catalogs.append(catalog)
                labels = catalog[3]
                for block in range(3):
                    pattern = tuple(j for j in range(4) if labels[block * 4 + j])
                    positions[role, block][pattern] += 1
            designs[audit_transfer(row["group"], *catalogs)] += 1
            cue_types.update(catalogs[0][4])
        except (ValueError, KeyError, TypeError, IndexError) as err:
            raise ValueError(f"Line {number} failed validation ({err})") from err
    expected = Counter(product(GROUPS, ("at least", "at most"), (True, False)))
    check(designs == expected, "Groups, comparators or lists are unbalanced")
    check(len(cue_types) == 24, "Repeated cue sentence across pairs")
    check(seen["categories"] == set(CATEGORIES), "Missing category")
    balanced = Counter({pattern: 2 for pattern in combinations(range(4), 2)})
    check(all(counts == balanced for counts in positions.values()), "Position balance")
    print("Verified 12 pairs, 24 distinct catalogs, 288 unique items and 144 matches.")
    print("All detail values, inclusive boundaries, labels and article links agree.")
    print("Verified all three cue conditions, list coverage and randomized block balance.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    audit(parser.parse_args().panel)
