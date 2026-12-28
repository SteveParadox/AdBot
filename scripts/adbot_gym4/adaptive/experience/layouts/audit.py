"""Check the serialized public panel without importing or running the generator."""

import argparse
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

# Vocabulary for identifying the cue in rendered paragraphs, independent of
# measurement labels, all orderings, numeric values and the generator's seed.
PAIRS = {
    "Handbells": ("Watering cans", "polished finish", "brushed finish"),
    "Picnic blankets": ("Accordion cases", "scarlet trim", "navy trim"),
    "Model locomotives": ("Bird feeders", "round window", "square window"),
    "Ceramic pitchers": ("Tool chests", "spiral emblem", "star emblem"),
    "Market umbrellas": ("Bass drums", "striped border", "dotted border"),
    "Bookends": ("Soap dishes", "scalloped edge", "straight edge"),
    "Bicycle baskets": ("Metronomes", "copper badge", "silver badge"),
    "Hand mirrors": ("Garden trowels", "an oval handle", "a rectangular handle"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON property")
    return result


class Page(HTMLParser):
    """Read visible text fields in document order and reject hidden attributes."""

    def __init__(self, html):
        super().__init__()
        self.stack = []
        self.fields = []
        self.links = []
        self.feed(html)
        self.close()
        require(not self.stack, "unclosed elements")
        self.title = self.fields[0][1]
        require(self.fields[:2] == [("title", self.title), ("h1", self.title)],
                "document title and heading disagree")
        self.fields = self.fields[2:]

    def handle_starttag(self, tag, attrs):
        require(tag in "html head meta title body main article header section div h1 h2 a p h3 ul li dl dt dd".split(),
                "unexpected element")
        if tag == "a":
            require(self.stack[-1] == "h2" and len(attrs) == 1 and attrs[0][0] == "href",
                    "expected a single linked heading")
            self.links.append(attrs[0][1])
        else:
            expected = {"html": [("lang", "en")], "meta": [("charset", "utf-8")]}
            require(attrs == expected.get(tag, []), "unexpected attributes")
        if tag != "meta":
            self.stack.append(tag)
        if tag == "article":
            self.fields.append(("article", None))

    def handle_endtag(self, tag):
        require(self.stack and self.stack.pop() == tag, "unbalanced elements")
        if tag == "article":
            self.fields.append(("/article", None))

    def handle_data(self, text):
        if text.strip():
            tag = self.stack[-1]
            if tag == "li":
                require(self.stack[-2] == "ul", "expected list")
            if tag in ("dt", "dd"):
                require(self.stack[-2] == "dl", "expected definition list")
            self.fields.append((tag, text.strip()))


def read_goal(goal, category, role):
    goal = goal.lower()
    require(category.lower() in goal and re.search(r"\bnames?\b", goal), "missing category or name request")
    request = re.findall(r"\b(?:all|exactly three)\b", goal)
    require(request == (["all"] if role == "source" else ["exactly three"]), "wrong quantity")
    bounds = re.findall(r"\b(at least|at most|no less than|no more than) (\d+) (mm|cm|g)\b", goal)
    require(len(bounds) == 1 and len(re.findall(r"\d+", goal)) == 1, "ambiguous bound")
    operator, raw, unit = bounds[0]
    return operator in ("at least", "no less than"), int(raw), unit


def inventory(inv, role, cues, domains, names, paths):
    require(set(inv) == {"domain", "objective", "html", "details", "gold"}, "inventory schema")
    host = inv["domain"]
    require(re.fullmatch(r"[a-z]+\.invalid", host) and host not in domains, "domain")
    domains.add(host)
    listing = Page(inv["html"])
    category = listing.title
    singular = "soap dish" if category == "Soap dishes" else category.lower()[:-1]
    lower, bound, unit = read_goal(inv["objective"], category, role)
    require(len(listing.links) == len(set(listing.links)) == 12, "expected twelve distinct links")
    require(set(listing.links) == set(inv["details"]) == set(inv["gold"]), "keys differ")
    require(len(listing.fields) == 8 * 12, "unexpected fields in listing")
    labels, features, measured, templates = [], [], set(), set()
    for i, path in enumerate(listing.links):
        require(re.fullmatch(r"/[0-9a-f]{20}", path) and path not in paths, "path reuse or format")
        paths.add(path)
        fields = listing.fields[8 * i:8 * (i + 1)]
        tags, texts = zip(*fields)
        require(" ".join(tags) in ("article a p h3 li li li /article", "article a h3 li li li p /article"),
                "article layout")
        name = texts[1]
        require(re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+", name) and name not in names, "item name")
        names.add(name)
        sentence = texts[tags.index("p")].lower()
        require(singular in sentence and len(sentence.split()) <= 15, "item description")
        which = [i for i, cue in enumerate(cues) if cue in sentence]
        require(len(which) == 1, "missing or ambiguous cue")
        cue = which[0]
        features.append(cue)
        descriptive = tuple(t for tag, t in fields if tag in ("h3", "li"))
        require(all(re.fullmatch(r"[A-Za-z ]+", t) for t in descriptive), "descriptive list")
        templates.add((tags, descriptive, sentence.replace(cues[cue], "*")))
        page = Page(inv["details"][path])
        require(not page.links and page.title == name and [t for t, _ in page.fields] == ["dt", "dd"],
                "detail layout or title")
        metric, value = (s for _, s in page.fields)
        require(metric.lower() in inv["objective"].lower() and metric.lower() not in sentence,
                "measurement and goal disagree")
        raw, actual_unit = value.split()
        require(raw.isdigit() and actual_unit == unit, "value or unit disagrees")
        amount = int(raw)
        measured.add(amount)
        match = amount >= bound if lower else amount <= bound
        record = inv["gold"][path]
        require(record == {"name": name, "match": match} and record["match"] is match, "incorrect gold")
        labels.append(match)
    require(len(templates) == 1, "unexpected variation beyond the cue and name")
    require(len(measured) == 12 and {bound - 1, bound, bound + 1} <= measured, "bound coverage")
    require(sum(labels) == 6 and sum(labels[:4]) == 2, "label balance")
    require(all(0 < sum(labels[k:k + 4]) < 4 for k in (4, 8)), "unmixed later block")
    return labels, features, lower, unit, templates.pop()[0]


def audit(data):
    rows = [json.loads(line, object_pairs_hook=unique_keys) for line in data.decode("utf-8").splitlines()]
    require(Counter(r["group"] for r in rows) == {"stable": 3, "changed": 3, "neutral": 2}, "groups")
    domains, names, paths, seen = set(), set(), set(), set()
    orders = {"source": [], "current": []}
    for row in rows:
        require(set(row) == {"source", "current", "group"}, "row schema")
        left = Page(row["source"]["html"]).title
        right = Page(row["current"]["html"]).title
        partner, a, b = PAIRS[left]
        require(left not in seen and right == partner, "reused category or wrong partner")
        seen.add(left)
        s, x, op, unit, layout = inventory(row["source"], "source", (a, b), domains, names, paths)
        c, y, other_op, other_unit, other_layout = inventory(row["current"], "current", (a, b), domains, names, paths)
        require((op, unit) == (other_op, other_unit) and layout != other_layout, "paired design")
        orders["source"].append(s)
        orders["current"].append(c)
        positive = x[s.index(True)]
        require(all(label == (cue == positive) for label, cue in zip(s, x)), "source association")
        if row["group"] == "neutral":
            for k in (0, 4, 8):
                require(len(set(zip(c[k:k + 4], y[k:k + 4]))) == 4, "neutral association")
        else:
            for i, (label, cue) in enumerate(zip(c, y)):
                same = label == (cue == positive)
                require(same == (row["group"] == "stable" or i < 4), "current association")
    for matrix in orders.values():
        require(all(sum(col) == 4 for col in zip(*matrix)), "position predicts outcomes")
        for group in ("stable", "changed", "neutral"):
            subset = [bits for row, bits in zip(rows, matrix) if row["group"] == group]
            require(all(0 < sum(col) < len(subset) for col in zip(*subset)), "unmixed group position")
        require(len({tuple(row[:4]) for row in matrix}) == 6, "first block coverage")
    same = sum(x == y for s, c in zip(orders["source"], orders["current"]) for x, y in zip(s, c))
    require(same == 48, "cross-catalog position agreement")
    require((len(names), len(domains), len(paths)) == (192, 16, 192), "global uniqueness")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    raw = parser.parse_args().panel.read_bytes()
    audit(raw)
    print(hashlib.sha256(raw).hexdigest())
