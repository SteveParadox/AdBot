"""Audit served facts and per-path ground truth independently of generate.py."""

from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
import json
import operator
import re
import sys


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def distinct(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Repeated key in input")
    return obj


class Page(HTMLParser):
    """Flat events keep tag order, attributes, text and cardinalities explicit."""

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.items = []
        self.feed(source)
        self.close()
        self.events = iter(self.items)

    def handle_starttag(self, tag, attrs):
        self.items.append((tag, attrs))

    def handle_endtag(self, tag):
        self.items.append(("/" + tag, []))

    def handle_data(self, text):
        self.items.append(("text", text))

    def fail(self, *args):
        raise ValueError("Unexpected markup")

    handle_comment = handle_decl = handle_pi = handle_startendtag = fail
    handle_entityref = handle_charref = unknown_decl = fail

    def consume(self, *tags):
        for tag in tags:
            require(next(self.events, None) == (tag, []), f"Expected {tag}")

    def text(self, tag):
        self.consume(tag)
        kind, data = next(self.events)
        require(kind == "text" and data.strip(), "Empty or nested text")
        self.consume("/" + tag)
        return data

    def link(self):
        kind, attrs = next(self.events)
        require(kind == "a" and len(attrs) == 1 and attrs[0][0] == "href", "Link attributes")
        path = attrs[0][1]
        require(re.fullmatch(r"/[a-f0-9]{24}", path), "Link must be opaque and local")
        kind, name = next(self.events)
        require(kind == "text" and re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+", name), "Name format")
        self.consume("/a")
        return path, name

    def end(self):
        self.consume("/main")
        require(next(self.events, None) is None, "Unexpected trailing content")


def inspect_index(html, target):
    page = Page(html)
    page.consume("main")
    require(page.text("h1") == target and page.text("p") == "200 records", "Index title or size")
    singular = target[:-3] + "y" if target.endswith("ies") else target.removesuffix("s")
    index = {}
    descriptions = set()
    for _ in range(200):
        page.consume("article", "h2")
        path, name = page.link()
        page.consume("/h2")
        sentence = page.text("p")
        require(re.fullmatch(rf"This {singular}(?: [a-z]+)+\.", sentence), "Listing syntax")
        require(path not in index and name not in index.values(), "Duplicate path or name")
        index[path] = name
        descriptions.add(sentence)
        page.consume("/article")
    page.end()
    require(len(descriptions) == 200, "Repeated sentence")
    return index


def read_detail(html, name, field, unit):
    page = Page(html)
    page.consume("main")
    require(page.text("h1") == name, "Broken attribution")
    page.consume("dl")
    require(page.text("dt") == field, "Field mismatch")
    measurement = page.text("dd")
    page.consume("/dl")
    page.end()
    require(re.fullmatch(rf"[1-9][0-9]* {unit}", measurement), "Unexpected quantity or unit")
    return int(measurement.removesuffix(" " + unit))


def verify(snapshot, index, field, unit, limit, compare):
    require(index.keys() == snapshot["details"].keys() == snapshot["gold"].keys(),
            "Path sets differ")
    observed = {}
    labels = {}
    for path, name in index.items():
        number = read_detail(snapshot["details"][path], name, field, unit)
        passed = compare(number, limit)
        label = snapshot["gold"][path]
        require(label.keys() == {"name", "match"} and label["name"] == name
                and label["match"] is passed, "Wrong label or attribution")
        observed[path] = number
        labels[path] = passed
    require({limit - 1, limit, limit + 1} <= set(observed.values()), "Missing boundary evidence")
    require(50 <= sum(labels.values()) <= 150, "Insufficient class coverage")
    return observed, labels


def main(path):
    pairs = defaultdict(dict)
    keys = {"objective", "html", "details", "gold", "domain", "variant"}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line, object_pairs_hook=distinct)
        variant = row["variant"]
        require(variant in ("stable", "shifted"), "Unknown schedule")
        require(row.keys() == (keys if variant == "stable" else keys | {"after"}), "Unknown fields")
        domain = row["domain"]
        require(variant not in pairs[domain], "Duplicate schedule")
        pairs[domain][variant] = row
    require(len(pairs) == 8, "Expected eight domains")
    seen_names, seen_paths, targets = set(), set(), set()
    counts = Counter()
    for pair in pairs.values():
        require(pair.keys() == {"stable", "shifted"}, "Missing schedule")
        base, other = pair["stable"], pair["shifted"]
        for key in ("objective", "html", "details", "gold"):
            require(base[key] == other[key], "Pair disagrees before switch")
        require(other["after"].keys() == {"details", "gold"}, "Missing after snapshot")
        match = re.fullmatch(
            r"Find all ([a-z]+) with ([a-z]+) (above|below|at most|at least) ([1-9][0-9]*) (cm|mm|kg)\.",
            base["objective"])
        require(match, "Objective grammar")
        target, field, relation, threshold, unit = match.groups()
        require(target not in targets, "Reused target")
        targets.add(target)
        check = {"above": operator.gt, "below": operator.lt, "at most": operator.le,
                 "at least": operator.ge}[relation]
        index = inspect_index(base["html"], target)
        require(seen_paths.isdisjoint(index) and seen_names.isdisjoint(index.values()), "Shared entity")
        seen_names.update(index.values())
        seen_paths.update(index)
        before, twin, after = [
            verify(snapshot, index, field, unit, int(threshold), check)
            for snapshot in (base, other, other["after"])
        ]
        require(before == twin, "Different initial evidence")
        require(Counter(before[0].values()) == Counter(after[0].values()), "Marginals drifted")
        changes = sum(before[1][p] != after[1][p] for p in index)
        require(changes >= 50, "Insufficient shift")
        # Any possible first ten entities stay on their first response.
        # Each can change the shifted snapshot's class count by at most one.
        require(60 <= sum(after[1].values()) <= 140, "Mixed schedule could lack class coverage")
        require(all((before[0][p] == after[0][p]) == (before[1][p] == after[1][p])
                    for p in index), "Same-label numerical drift")
        counts["pairs"] += 1
        counts["initial_matches"] += sum(before[1].values())
        counts["shifted_snapshot_matches"] += sum(after[1].values())
        counts["changed_labels"] += changes
        counts["validated_details"] += 3 * len(index)
    print(json.dumps(dict(counts, unique_entities=len(seen_paths)), sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) == 2 else Path("public.jsonl"))
