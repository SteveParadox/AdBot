"""Check the corpus from its HTML and English requests without the generator."""
import argparse
from collections import Counter, defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


class Page(HTMLParser):
    """Parse the restricted HTML into a stream of tags and text nodes."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.nodes = []
        self.feed(html)
        self.close()
        self.events = iter(self.nodes)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, attrs))

    def handle_endtag(self, tag):
        self.nodes.append(("/" + tag, []))

    def handle_data(self, data):
        if data.strip():
            self.nodes.append(("text", data))

    def handle_comment(self, data):
        raise ValueError("unexpected HTML comment")

    def handle_decl(self, decl):
        raise ValueError("unexpected HTML declaration")

    def handle_pi(self, data):
        raise ValueError("unexpected processing instruction")

    def read(self, expected):
        tag, content = next(self.events, (None, None))
        require(tag == expected, "unexpected HTML structure")
        return content

    def tag(self, expected):
        require(self.read(expected) == [], "unexpected attribute")

    def field(self, tag):
        self.tag(tag)
        content = self.read("text")
        self.tag("/" + tag)
        return content

    def finish(self):
        require(next(self.events, None) is None, "extra HTML content")


def parse_listing(html):
    page = Page(html)
    page.tag("main")
    category = page.field("h1")
    require(re.fullmatch(r"[a-z ]+s", category), "invalid category")
    require(page.field("p") == "200 records", "invalid count")
    paragraphs = set()
    items = {}
    for _ in range(200):
        page.tag("article")
        page.tag("h2")
        attrs = page.read("a")
        require(len(attrs) == 1 and attrs[0][0] == "href", "invalid anchor")
        path = attrs[0][1]
        require(re.fullmatch(r"/[a-z]{15}", path), "invalid path")
        require(path not in items, "duplicate path")
        name = page.read("text")
        require(re.fullmatch(r"[A-Z]{4}-[A-Z]{4}", name), "invalid catalog name")
        page.tag("/a")
        page.tag("/h2")
        paragraph = page.field("p")
        require(paragraph not in paragraphs, "duplicate description")
        paragraphs.add(paragraph)
        require(re.fullmatch(r"[a-zA-Z '.-]+", paragraph), "unexpected listing data")
        parts = re.fullmatch(
            r"(The|This) " + re.escape(category[:-1]) +
            r" ([^.]+?) and ([^.]+)\. ([^.]+)\.", paragraph,
        )
        require(parts, "invalid catalog description")
        items[path] = (name, parts.groups())
        page.tag("/article")
    page.tag("/main")
    page.finish()
    return category, items


def parse_request(request, category):
    pattern = (
        r"(?:Find all|Which|List all|List the|Identify the) " + re.escape(category) +
        r" (?:with a|have a|whose) ([a-z ]+?) (?:of|is) "
        r"(at least|at most) ([1-9][0-9]*) ([A-Za-z]+)[.?]"
    )
    parsed = re.fullmatch(pattern, request)
    require(parsed, "unrecognized objective")
    prop, direction, threshold, unit = parsed.groups()
    require(unit in {"W", "ms", "L", "m", "g", "mm", "mL", "cm"}, "unknown unit")
    return prop, direction, int(threshold), unit


def parse_detail(html, name, prop, unit):
    page = Page(html)
    page.tag("main")
    require(page.field("h1") == name, "detail title mismatch")
    page.tag("dl")
    require(page.field("dt") == prop, "property mismatch")
    value = re.fullmatch(r"([1-9][0-9]*) " + re.escape(unit), page.field("dd"))
    require(value, "invalid measurement")
    page.tag("/dl")
    page.tag("/main")
    page.finish()
    return int(value.group(1))


def check_state(row, items, request):
    prop, direction, threshold, unit = request
    details, gold = row["details"], row["gold"]
    require(list(details) == list(gold) == list(items), "incorrect path list or order")
    values, labels = {}, {}
    for path, (name, _) in items.items():
        value = parse_detail(details[path], name, prop, unit)
        qualifies = value >= threshold if direction == "at least" else value <= threshold
        require(gold[path] == {"name": name, "match": qualifies}, "incorrect answer")
        require(type(gold[path]["match"]) is bool, "non-boolean label")
        values[path], labels[path] = value, qualifies
    require(40 <= sum(labels.values()) <= 120, "prevalence outside range")
    near_miss = threshold - 1 if direction == "at least" else threshold + 1
    require(threshold in values.values(), "missing threshold match")
    require(near_miss in values.values(), "missing near miss")
    return values, labels


def grouped_counts(items, labels, axis, levels):
    groups = defaultdict(list)
    for path, (_, parts) in items.items():
        groups[parts[axis]].append(labels[path])
    require(len(groups) == levels, "wrong number of alternatives")
    require(all(len(g) == 200 // levels for g in groups.values()), "unbalanced wording")
    return {key: sum(group) for key, group in groups.items()}


def check_design(items, initial, later):
    # Infer the cue frequencies from each phrase in the parsed paragraphs.
    # No per-domain answer key, expected order, or seed is needed.
    first = grouped_counts(items, initial, 1, 4)
    last = grouped_counts(items, later, 1, 4)
    control = len(set(first.values())) == 1
    if control:
        require(first == last, "control distribution changed")
    else:
        for counts in (first, last):
            high = sum(35 <= n <= 45 for n in counts.values())
            low = sum(5 <= n <= 15 for n in counts.values())
            require(high == low == 2, "cue noise outside design range")
        require(all((first[k] > 25) != (last[k] > 25) for k in first), "no reversal")
    for labels in (initial, later):
        for axis, levels in ((0, 2), (2, 5), (3, 5)):
            counts = grouped_counts(items, labels, axis, levels).values()
            require(max(counts) - min(counts) <= (0 if control else 2),
                    "unbalanced secondary wording")
    return control


def audit(path):
    with path.open(encoding="utf-8") as source:
        rows = [json.loads(line, object_pairs_hook=unique_object) for line in source]
    require(len(rows) == 16, "expected sixteen JSON lines")
    domains, categories, paths, names = set(), set(), set(), set()
    controls = 0
    common = {"domain", "objective", "html", "details", "gold"}
    for baseline, shifted in zip(rows[::2], rows[1::2]):
        require(set(baseline) == common | {"variant"}, "incorrect baseline fields")
        require(set(shifted) == common | {"variant", "after"}, "incorrect drift fields")
        require(baseline["variant"] == "stable" and shifted["variant"] == "shifted",
                "incorrect pair order")
        after = shifted["after"]
        require(set(after) == {"details", "gold"}, "incorrect later fields")
        require(all(shifted[key] == baseline[key] for key in common), "pair mismatch")
        domain = baseline["domain"]
        require(re.fullmatch(r"[a-z]+\.test", domain), "invalid domain")
        domains.add(domain)
        category, items = parse_listing(baseline["html"])
        categories.add(category)
        paths.update(items)
        names.update(name for name, _ in items.values())
        request = parse_request(baseline["objective"], category)
        values, first = check_state(baseline, items, request)
        check_state(shifted, items, request)
        new_values, last = check_state(after, items, request)
        require(Counter(values.values()) == Counter(new_values.values()),
                "changed measurement distribution")
        require(first != last, "no changed labels")
        controls += check_design(items, first, last)
    require(len(domains) == len(categories) == 8, "repeated task")
    require(len(paths) == len(names) == 1600, "reused record identity")
    require(controls == 2, "incorrect number of controls")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    try:
        audit(parser.parse_args().input)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print("Verified 8 task pairs, 1600 unique records and 4800 detail labels.")


if __name__ == "__main__":
    main()
