"""Audit a panel using only its objectives, visible pages and declared metadata."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import operator
from pathlib import Path
import re
from xml.etree import ElementTree as ET


GOAL = re.compile(
    r"Find (all|exactly three) ([a-z]+) whose ([a-z]+(?: [a-z]+)*) "
    r"is (at least|at most) ([1-9][0-9]*) (mm|cm|kg|g|W|Hz|s|N|ms|V)\."
)
COMPARE = {"at least": operator.ge, "at most": operator.le}
ROLES = ("source", "current")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    obj = dict(items)
    check(len(obj) == len(items), "duplicate JSON key")
    return obj


def document(markup, title):
    # All void elements in this HTML subset are self-closing. Parse the
    # document strictly so bad nesting cannot silently alter the recovered DOM.
    doctype, content = markup.split("\n", 1)
    check(doctype.lower() == "<!doctype html>" and "<!" not in content
          and "<?" not in content, "unexpected declaration")
    root = ET.fromstring(content)
    check(root.tag == "html" and root.attrib == {"lang": "en"}, "document root")
    check([e.tag for e in root] == ["head", "body"], "head and body")
    head, body = root
    check([e.tag for e in head] == ["meta", "title"]
          and head[0].attrib == {"charset": "utf-8"} and head[1].text == title,
          "head metadata")
    check(len(body) == 1 and body[0].tag == "main", "main element")
    main = body[0]
    check(main[0].tag == "h1" and main[0].text == title, "page identity")
    for node in root.iter():
        if node.tag == "a":
            check(list(node.attrib) == ["href"], "link attributes")
        elif node.tag not in ("meta", "html"):
            check(not node.attrib, "unexpected attributes")
        if node.tag in ("title", "h1", "a", "p", "dt", "dd"):
            check(not len(node) and node.text, "expected plain visible text")
        else:
            check(not (node.text or "").strip(), "stray text")
        check(not (node.tail or "").strip(), "stray trailing text")
    return main[1:]


def inventory(html, heading):
    rows = document(html, heading)
    if len(rows) == 1 and rows[0].tag == "ul":
        rows = list(rows[0])
        check(all(e.tag == "li" for e in rows), "list child")
    else:
        check(all(e.tag in ("article", "section") for e in rows), "record wrapper")
    check(len(rows) == 12, "listing length")
    layouts = {" ".join(e.tag for e in row.iter()) for row in rows}
    check(len(layouts) == 1, "mixed record types")
    layout = layouts.pop()
    check(layout in ("article h2 a p", "li h2 a p", "section header h2 a p",
                     "li article h2 a p"), "unrecognized record structure")
    entries = []
    for row in rows:
        link = row.find(".//h2/a")
        check(link is not None, "missing heading link")
        path, name = link.get("href"), link.text
        check(re.fullmatch(r"/[a-z]+", path), "nonlocal link")
        check(re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+", name), "item name")
        description = row.findtext(".//p")
        check(re.fullmatch(r"[A-Z][a-z]*(?: [a-z]+){5,15}\.", description),
              "expected a short affirmative sentence")
        entries.append((path, name, description))
    return layout, entries


def feature_rule(words, labels):
    # Infer the only complementary pair of words with six occurrences each.
    # Neither the feature vocabulary nor its direction is imported or supplied.
    where = defaultdict(set)
    for i, sentence in enumerate(words):
        for token in sentence:
            where[token].add(i)
    halves = [token for token in where if len(where[token]) == 6]
    cuts = [(x, y) for x, y in combinations(halves, 2) if where[x].isdisjoint(where[y])]
    check(len(cuts) == 1, "ambiguous feature partition")
    x, y = cuts[0]
    features = [i in where[x] for i in range(12)]
    check(sum(features[:4]) == 2, "feature imbalance in prefix")
    for grouping in (labels, features):
        length_delta = sum(len(s) * (1 if g else -1) for s, g in zip(words, grouping))
        check(abs(length_delta) <= 6, "sentence length imbalance")
        for token in where.keys() - {x, y}:
            delta = sum(1 if grouping[i] else -1 for i in where[token])
            check(abs(delta) <= 2, "incidental word imbalance")
    cells = list(zip(features, labels))
    agreement = [f == y for f, y in cells]
    if len(set(agreement)) == 1:
        return "stable"
    if sum(agreement[:6]) in (0, 6) and sum(agreement) == 6:
        return "changed"
    check(Counter(cells) == {(a, b): 3 for a in (False, True) for b in (False, True)}
          and len(set(cells[:4])) == 4, "not independent in full inventory or prefix")
    return "null"


def recover(case, role, group):
    check(set(case) == {"domain", "objective", "html", "details", "gold"}, "case keys")
    check(re.fullmatch(r"[a-z]+\.test", case["domain"]), "synthetic domain")
    objective = GOAL.fullmatch(case["objective"])
    check(objective, "objective grammar")
    count, plural, label, direction, raw_cut, unit = objective.groups()
    check(count == ("all" if role == "source" else "exactly three"), "goal size")
    threshold = int(raw_cut)
    layout, entries = inventory(case["html"], plural.capitalize())
    singular = plural[:-2] if plural.endswith("ches") else plural[:-1]
    words = [desc[:-1].lower().split() for _, _, desc in entries]
    check(all(sentence.count(singular) == 1 for sentence in words), "category assertion")
    expected, values, labels = {}, [], []
    for path, name, _ in entries:
        content = document(case["details"][path], name)
        check(len(content) == 1 and content[0].tag == "dl"
              and [e.tag for e in content[0]] == ["dt", "dd"], "single definition")
        term, measurement = content[0]
        check(term.text == label.capitalize(), "measurement attribute")
        quantity = re.fullmatch(r"([1-9][0-9]*) ([A-Za-z]+)", measurement.text)
        check(quantity and quantity[2] == unit, "quantity or unit")
        value = int(quantity[1])
        match = COMPARE[direction](value, threshold)
        expected[path] = {"name": name, "match": match}
        values.append(value)
        labels.append(match)
    check(len(set(values)) == 12 and threshold in values, "distinct values or boundary")
    check(len(expected) == 12 and expected.keys() == case["details"].keys(), "detail paths")
    check([sum(labels[:n]) for n in (4, 5, 12)] == [2, 2, 6], "eligibility counts")
    check(feature_rule(words, labels) == ("stable" if role == "source" else group),
          "feature association")
    # Consult gold only after recovering all records from linked markup.
    check(expected == case["gold"] and all(type(v["match"]) is bool
          for v in case["gold"].values()), "gold disagreement")
    return (layout, direction, tuple(labels), entries,
            (case["domain"], plural, label, threshold))


def audit(data):
    rows = [json.loads(line, object_pairs_hook=unique_keys)
            for line in data.decode("utf-8").splitlines()]
    check(len(rows) == 8, "pair count")
    check(Counter(row["group"] for row in rows) == {"stable": 4, "changed": 2, "null": 2},
          "group counts")
    metadata, records = [], []
    masks, layouts = defaultdict(list), defaultdict(list)
    directions = defaultdict(Counter)
    by_comparison, by_group = defaultdict(list), defaultdict(list)
    for i, row in enumerate(rows, 1):
        check(set(row) == {"source", "current", "group"}, "pair keys")
        for role in ROLES:
            try:
                layout, direction, labels, entries, fields = recover(row[role], role, row["group"])
            except (ValueError, KeyError, IndexError, TypeError, ET.ParseError) as error:
                raise ValueError(f"pair {i}, {role}: {error}") from error
            metadata.append(fields)
            records.extend(entries)
            masks[role].append(labels)
            layouts[role].append(layout)
            by_comparison[role, direction].append(labels)
            by_group[role, row["group"]].append(labels)
            if role == "source":
                comparison = direction
                directions[row["group"]][direction] += 1
            else:
                check(comparison == direction, "comparison mismatch")
        check(layouts["source"][-1] != layouts["current"][-1], "layout reuse in pair")
    check(all(counts["at most"] == counts["at least"] for counts in directions.values()),
          "comparison imbalance")
    check(all(len(set(column)) == 16 for column in zip(*metadata)), "catalog reuse")
    check(all(len(set(column)) == 192 for column in zip(*records)), "record reuse")
    check(len({mask[5:] for role in ROLES for mask in masks[role]}) == 16, "reused suffix")
    for subset in by_comparison.values():
        counts = [sum(column) for column in zip(*subset)]
        check(counts[:4] == [2] * 4 and set(counts[5:]) == {2, 3},
              "position bias by comparison")
    for subset in by_group.values():
        baseline = len(subset) // 2
        counts = [sum(column) for column in zip(*subset)]
        check(set(counts[5:]) == {baseline, baseline + 1}, "group suffix bias")
    aggregate = [sum(column) for column in zip(*(masks["source"] + masks["current"]))]
    check(set(aggregate[5:]) == {9, 10}, "aggregate suffix bias")
    for role in ROLES:
        check(len({m[:4] for m in masks[role]}) == 6, "missing prefix arrangement")
        totals = [sum(slot) for slot in zip(*masks[role])]
        check(totals[:5] == [4, 4, 4, 4, 0] and set(totals[5:]) == {4, 5}, "position bias")
        check(sorted(Counter(layouts[role]).values()) == [2, 2, 2, 2], "layout imbalance")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", nargs="?", type=Path, default=Path("panel.jsonl"))
    data = parser.parse_args().panel.read_bytes()
    audit(data)
    print("PASS  8 pairs  16 catalogs  192 records  96 eligible  4 stable  2 changed  2 null")
    print("SHA-256", sha256(data).hexdigest())


if __name__ == "__main__":
    main()
