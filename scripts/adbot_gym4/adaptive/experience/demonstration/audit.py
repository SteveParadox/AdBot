"""Check a generated panel without importing the generator or its source data."""

import argparse
import json
import operator
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree


INDEX_TAGS = {
    "main", "header", "h1", "section", "div", "ul", "li", "table",
    "tbody", "tr", "td", "article", "h2", "a", "p",
}
DETAIL_TAGS = {"main", "h1", "dl", "dt", "dd"}
TEXT_TAGS = {"h1", "a", "p", "dt", "dd"}
REQUEST = re.compile(
    r"List (all|exactly three) ([a-z]+) with a ([a-z]+(?: [a-z]+)*) "
    r"of (at least|at most) ([1-9][0-9]*) ([A-Za-z]+)\."
)
SUMMARY = re.compile(
    r"([A-Z][a-z]+) is a ([a-z]+) (?:with|featuring|that has|that features) "
    r"([A-Za-z ]+) and ([A-Za-z ]+)\."
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key")
    return result


def page(fragment, allowed):
    # The fixtures use a well-formed subset of HTML with no optional end tags.
    require(type(fragment) is str, "Page must be text")
    require("<!" not in fragment and "<?" not in fragment, "Unexpected markup")
    root = ElementTree.fromstring(fragment)
    require(root.tag == "main" and not root.findall(".//main"), "Expected one main")
    for node in root.iter():
        require(node.tag in allowed, "Unexpected element")
        attrs = {"href"} if node.tag == "a" else set()
        require(set(node.attrib) == attrs, "Unexpected attributes")
        require(not node.tail, "Unexpected trailing text")
        if node.tag in TEXT_TAGS:
            require(bool(node.text) and len(node) == 0, "Invalid text element")
        else:
            require(not node.text, "Unexpected text in a container")
    return root


def one(root, selector):
    nodes = root.findall(selector)
    require(len(nodes) == 1, f"Expected one {selector}")
    return nodes[0]


def structure(root):
    return root.tag, tuple(structure(child) for child in root)


def read_detail(fragment, name, field, unit):
    detail = page(fragment, DETAIL_TAGS)
    require([child.tag for child in detail] == ["h1", "dl"], "Invalid detail page")
    require([child.tag for child in detail[1]] == ["dt", "dd"], "Invalid measurement")
    require(detail[0].text == name, "Detail heading differs from item name")
    require(detail[1][0].text == field.capitalize(), "Detail field differs from request")
    reading = re.fullmatch(r"([0-9]+) ([A-Za-z]+)", detail[1][1].text)
    require(reading and reading[2] == unit, "Invalid reading or unit")
    return int(reading[1])


@dataclass(frozen=True)
class Reading:
    path: str
    name: str
    summary: str
    features: tuple[str, str]
    value: int
    match: bool


def inspect_case(case, expected_count):
    require(set(case) == {"domain", "objective", "html", "details", "gold"}, "Invalid case")
    request = REQUEST.fullmatch(case["objective"])
    require(request, "Unrecognized request")
    count, category, field, relation, number, unit = request.groups()
    require(count == expected_count and case["domain"] == category, "Wrong task or domain")
    bound = int(number)
    compare = {"at most": operator.le, "at least": operator.ge}[relation]
    catalog = page(case["html"], INDEX_TAGS)
    require(one(catalog, ".//h1").text == category.capitalize(), "Wrong category")
    for tag in ("article", "h2", "a", "p"):
        require(len(catalog.findall(".//" + tag)) == 12, f"Expected 12 {tag} elements")
    rows = []
    for card in catalog.iter("article"):
        title = one(card, ".//h2")
        link = one(title, "./a")
        require(one(card, ".//a") is link and len(title) == 1, "Invalid link placement")
        path = link.get("href")
        require(re.fullmatch(r"/detail/[a-f0-9]{16}", path), "Unexpected detail route")
        sentence = one(card, ".//p").text
        summary = SUMMARY.fullmatch(sentence)
        require(summary and link.text == summary[1], "Summary lacks the named item")
        kind = summary[2]
        plural = kind + ("es" if kind.endswith("ch") else "s")
        require(plural == category, "Item type differs from catalog")
        value = read_detail(case["details"][path], link.text, field, unit)
        rows.append(Reading(
            path, link.text, sentence, (summary[3], summary[4]), value, compare(value, bound)
        ))

    # Compare with supplied labels only after reconstructing every decision.
    expected = {r.path: {"name": r.name, "match": r.match} for r in rows}
    require(len(expected) == 12 and set(case["details"]) == set(expected), "Wrong detail paths")
    require(case["gold"] == expected, "Labels differ from visible measurements")
    require(all(type(x["match"]) is bool for x in case["gold"].values()), "Non-Boolean label")
    require(sum(r.match for r in rows[:4]) == 2, "Unexpected initial balance")
    require(sum(r.match for r in rows) == 6, "Unexpected catalog balance")
    require(sum(r.value == bound for r in rows) == 1, "Missing or repeated boundary")
    return rows, field, unit, relation, bound, structure(catalog)


def infer_group(rows):
    frequencies = Counter(feature for row in rows for feature in row.features)
    require(Counter(frequencies.values()) == {6: 2, 1: 12}, "Unexpected feature frequencies")
    repeated = {feature for feature, count in frequencies.items() if count == 6}
    require(all(len(repeated.intersection(r.features)) == 1 for r in rows), "Ambiguous group")
    marker = min(repeated)
    same = [(marker in r.features) == r.match for r in rows]
    if len(set(same)) == 1:
        return "stable"
    if len(set(same[:6])) == len(set(same[6:])) == 1:
        return "changed"
    for feature in repeated:
        matches = [r.match for r in rows if feature in r.features]
        require(sum(matches) == 3, "Unbalanced null feature")
    return "null"


def audit(path):
    groups = Counter()
    relations = Counter()
    seen = {}
    total = 0

    def distinct(scope, value):
        values = seen.setdefault(scope, set())
        require(value not in values, f"Duplicate {scope}")
        values.add(value)

    with path.open(encoding="utf-8") as panel:
        for index, line in enumerate(panel, 1):
            pair = json.loads(line, object_pairs_hook=unique_keys)
            require(set(pair) == {"source", "current", "group"}, f"Invalid pair {index}")
            groups[pair["group"]] += 1
            comparisons = set()
            bounds = set()
            for role, count in (("source", "all"), ("current", "exactly three")):
                case = pair[role]
                rows, field, unit, relation, bound, layout = inspect_case(case, count)
                require(infer_group(rows) == pair["group"], f"Incorrect group in pair {index}")
                comparisons.add(relation)
                bounds.add(bound)
                distinct("domain", case["domain"])
                distinct("field", field)
                distinct("unit", unit)
                distinct("layout", layout)
                distinct("label sequence", tuple(r.match for r in rows))
                for row in rows:
                    distinct("name", row.name)
                    distinct("path", row.path)
                    distinct("sentence", row.summary)
                total += len(rows)
            require(len(comparisons) == 1 and len(bounds) == 2, f"Inconsistent pair {index}")
            relations.update(comparisons)
    require(groups == {"stable": 4, "changed": 2, "null": 2}, "Incorrect group totals")
    require(relations == {"at most": 4, "at least": 4}, "Incorrect comparison totals")
    print(f"Passed {sum(groups.values())} pairs, {len(seen['domain'])} domains, {total} items")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    audit(parser.parse_args().panel)
