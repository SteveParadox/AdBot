"""Check the published JSONL using only its instructions and HTML as evidence."""

import argparse
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
import operator
from pathlib import Path
import re


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(items):
    check(len(dict(items)) == len(items), "duplicate JSON key")
    return dict(items)


@dataclass
class Element:
    tag: str
    attributes: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    text: str = ""

    def elements(self, *expected):
        check(not self.text.strip(), f"stray text inside {self.tag}")
        check(tuple(e.tag for e in self.children) == expected, f"bad structure inside {self.tag}")
        return self.children

    def literal(self):
        check(not self.children and self.text.strip() == self.text and self.text,
              f"expected plain text in {self.tag}")
        return self.text


class Page(HTMLParser):
    """Accept the static documents used in this panel, with strict nesting."""

    def __init__(self, html):
        super().__init__()
        self.stack = [Element("root")]
        self.declared = False
        self.feed(html)
        self.close()
        check(self.declared and len(self.stack) == 1, "missing doctype or closing tag")
        root, = self.stack[0].elements("html")
        head, body = root.elements("head", "body")
        meta, title = head.elements("meta", "title")
        meta.elements()
        self.main, = body.elements("main")
        check(self.main.children and self.main.children[0].tag == "h1", "missing main heading")
        self.title = self.main.children[0].literal()
        check(title.literal() == self.title, "title differs from H1")

    def handle_decl(self, decl):
        check(decl.lower() == "doctype html" and not self.declared, "unexpected declaration")
        self.declared = True

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            check(len(attrs) == 1 and attrs[0][0] == "href", "invalid link")
            check(re.fullmatch(r"/[a-f0-9]{18}", attrs[0][1]), "invalid profile path")
        else:
            expected = {"html": [("lang", "en")], "meta": [("charset", "utf-8")]}
            check(attrs == expected.get(tag, []), "unexpected attributes")
        node = Element(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag != "meta":
            self.stack.append(node)

    def handle_endtag(self, tag):
        check(len(self.stack) > 1 and self.stack.pop().tag == tag, f"unexpected closing {tag}")

    def handle_data(self, data):
        self.stack[-1].text += data

    def handle_comment(self, data):
        raise ValueError("unexpected comment")

    def handle_pi(self, data):
        raise ValueError("unexpected processing instruction")


PROMPT = re.compile(
    r"(?:Find|List the names of|Name|Identify) (all|exactly three) ([a-z ]+?) "
    r"(?:with an? ([a-z ]+) of|whose ([a-z ]+) is) (at least|at most) "
    r"([1-9][0-9]*) (g|kg|mm|cm|cm²)\.(?: (?:Return|Give) their names\.)?"
)


@dataclass
class Evidence:
    attribute: str
    direction: str
    matches: tuple
    features: tuple


def parse_case(case, role, seen):
    check(set(case) == {"domain", "objective", "html", "details", "gold"}, "case schema")
    site = case["domain"]
    check(re.fullmatch(r"[a-z]+-[a-z]+\.invalid", site), "invalid synthetic domain")
    seen("domain", site)
    prompt = PROMPT.fullmatch(case["objective"])
    check(prompt, "unrecognized objective")
    amount, plural, field1, field2, direction, threshold, unit = prompt.groups()
    check(amount == ("all" if role == "source" else "exactly three"), "request size")
    attribute = field1 or field2
    compare = operator.ge if direction == "at least" else operator.le
    seen("target", plural)
    check(plural.endswith("s"), "expected plural target")
    singular = plural[:-2] if plural.endswith("brushes") else plural[:-1]
    index = Page(case["html"])
    check(index.title == plural.capitalize(), "objective and H1 disagree")
    _, *articles = index.main.elements("h1", *(["article"] * 12))
    names, paths, components, labels, numbers = [], [], [], [], []
    for article in articles:
        if len(article.children) > 1 and article.children[1].tag == "p":
            heading, prose, caption, listing = article.elements("h2", "p", "h3", "ul")
        else:
            heading, caption, listing, prose = article.elements("h2", "h3", "ul", "p")
        link, = heading.elements("a")
        path = link.attributes["href"]
        name = link.literal()
        seen("profile path", path)
        seen("name", name.casefold())
        names.append(name)
        paths.append(path)
        description = re.fullmatch(
            rf"(?:This|The) {re.escape(singular)} ([a-zA-Z ]+)\.", prose.literal()
        )
        check(description, f"expected one singular description for {name}")
        seen("observation", description[1])
        caption.literal()
        parts = {item.literal() for item in listing.elements("li", "li", "li")}
        check(len(parts) == 3, f"repeated component at {path}")
        components.append(parts)

        profile = Page(case["details"][path])
        check(profile.title == name, f"wrong profile name at {path}")
        _, definition = profile.main.elements("h1", "dl")
        term, value = definition.elements("dt", "dd")
        check(term.literal() == attribute.capitalize(), f"wrong measurement at {path}")
        literal = re.fullmatch(rf"([1-9][0-9]*) {re.escape(unit)}", value.literal())
        check(literal, f"wrong number or unit at {path}")
        number = int(literal[1])
        numbers.append(number)
        labels.append(compare(number, int(threshold)))

    check(set(paths) == set(case["details"]) == set(case["gold"]), "profile coverage")
    check(len(set(numbers)) == 12 and int(threshold) in numbers, "missing or repeated boundary")
    check(sum(labels) == 6 and sum(labels[:4]) == 2, "overall or prefix eligibility count")
    seen("label order", tuple(labels))
    for path, name, label in zip(paths, names, labels):
        gold = case["gold"][path]
        check(set(gold) == {"name", "match"} and gold["name"] == name
              and gold["match"] is label, f"gold mismatch at {path}")

    counts = Counter(part for parts in components for part in parts)
    frequent = {part for part, count in counts.items() if count == 6}
    check(len(frequent) == 2 and max(counts.values()) == 6, "feature frequencies")
    choices = [parts & frequent for parts in components]
    check(all(len(choice) == 1 for choice in choices), "feature coverage")
    return Evidence(attribute, direction, tuple(labels), tuple(next(iter(c)) for c in choices))


def verify_relation(source, current, group):
    check(source.direction == current.direction, "comparison direction changed")
    check(source.attribute != current.attribute, "measurement reused")
    check(set(source.features) == set(current.features), "features do not transfer")
    associated = source.features[source.matches.index(True)]
    check(tuple(part == associated for part in source.features) == source.matches,
          "source association is imperfect")
    transferred = tuple(part == associated for part in current.features)
    if group == "null":
        for length in (4, 12):
            cells = Counter(zip(transferred[:length], current.matches[:length]))
            check(len(cells) == 4 and set(cells.values()) == {length // 4},
                  "null relation is unbalanced")
    else:
        check(group in ("stable", "changed"), "unknown group")
        agreements = [a == b for a, b in zip(transferred, current.matches)]
        expected = [True] * 12 if group == "stable" else [True] * 6 + [False] * 6
        check(agreements == expected, "wrong transfer pattern")


def audit(path):
    groups = Counter()
    visited = set()

    def seen(kind, value):
        check((kind, value) not in visited, f"repeated {kind}: {value}")
        visited.add((kind, value))

    with path.open(encoding="utf-8") as stream:
        for number, raw in enumerate(stream, start=1):
            try:
                row = json.loads(raw, object_pairs_hook=unique_object)
                check(set(row) == {"source", "current", "group"}, "pair schema")
                source = parse_case(row["source"], "source", seen)
                current = parse_case(row["current"], "current", seen)
                verify_relation(source, current, row["group"])
                groups[row["group"]] += 1
            except (KeyError, TypeError, IndexError, ValueError) as error:
                raise ValueError(f"line {number}: {error}") from error
    check(groups == {"stable": 4, "changed": 2, "null": 2}, "wrong group counts")
    print("PASS | 8 pairs (4 stable, 2 changed, 2 null) | 16 inventories | "
          "192 profiles | 96 eligible | 16 prefixes | 8 relationships")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="panel JSONL file")
    try:
        audit(parser.parse_args().file)
    except ValueError as error:
        parser.error(str(error))
