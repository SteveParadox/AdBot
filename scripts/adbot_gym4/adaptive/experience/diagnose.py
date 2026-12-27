"""Public post-mortem on verification eligibility. No browser or policy claims.

Measure every initial profile in the retired listing design. Linearize plain
markup into a listing and field. This bypasses admission, observation and
selection, so it cannot establish browser outcomes or trusted support.
"""

import argparse
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import resource
from time import process_time_ns

from app.agent.adaptive import learning, samples
from app.agent.adaptive.inventory import AttributedDirectory
from app.agent.adaptive.logic import fingerprint
from app.agent.adaptive.requirements import compile_request
from app.security import Policy
from .capacity import SITE, observe, row


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = {}
        self.paths = []
        self.active = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "a" and "href" in dict(attrs):
            self.paths.append(dict(attrs)["href"])
        if tag in {"h1", "h2", "dt", "dd", "p"}:
            self.tags.setdefault(tag, []).append("")
            self.active = tag

    def handle_endtag(self, tag):
        if self.active == tag:
            self.active = None

    def handle_data(self, data):
        if self.active:
            self.tags[self.active][-1] += data


def profile(spec, title, name, summary, term, value):
    book = AttributedDirectory(spec, SITE, Policy(["capacity.invalid"]), max_rows=500, max_bytes=3_000_000)
    detail = SITE + "item/"
    item = row(name, summary, fields={}, links=[detail], role="article")
    observe(book, 1, SITE, title, [item], [])
    if not book.available({}):
        return "unknown", "no_lead"
    book.issued(detail)
    measurement = row(name, "", fields={term: value}, links=[], role="profile")
    observe(book, 2, detail, name, [measurement], [])
    parts = book.items[name]
    current = book.state["records"][name]
    verdict = current["classification"]
    filters = samples.requirements(spec)
    if not filters or not samples.measure(filters, measurement):
        return verdict, "property"
    if not samples.unqualified(spec, parts[0][0], item):
        return verdict, "listing"
    scope = learning.Cohort("example", "one", "local", spec.identity, fingerprint("diagnostic"))
    card = samples.summary(name, parts)
    proof = samples.observation(scope, spec, filters, card, parts, current, 2)
    return verdict, proof.value if proof else "insufficient"


def diagnose(example):
    spec = compile_request(example["objective"])
    listing = Markup(example["html"])
    [title] = listing.tags["h1"]
    paths = listing.paths
    assert len(paths) == len(set(paths)) == 200
    answers = []
    for name, summary, path in zip(listing.tags["h2"], listing.tags["p"][-200:], paths, strict=True):
        page = Markup(example["details"][path])
        assert page.tags["h1"] == [name]
        [key] = page.tags["dt"]
        [observed] = page.tags["dd"]
        answers.append((path, name, *profile(spec, title, name, summary, key, observed)))
    counts = Counter()
    for path, name, verdict, sample in answers:
        expected = example["gold"][path]
        assert expected["name"] == name and type(expected["match"]) is bool
        positive = expected["match"]
        counts["records"] += 1
        counts["eligible"] += positive
        counts[f"verdict_{verdict}"] += 1
        counts["unsupported"] += verdict == "match" and not positive
        counts["false_exclusion"] += verdict == "excluded" and positive
        counts[f"gate_{sample}"] += 1
        counts["admitted"] += sample in {"match", "nonmatch"}
        counts["wrong"] += sample in {"match", "nonmatch"} and (sample == "match") != positive
    return dict(domain=example["domain"], counts=dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("listing", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    inputs = args.listing.read_bytes()
    digest = sha256(inputs).hexdigest()
    if digest not in (
        "e95aaa3a226b28dbb6a32635da46845ac979d63f7a29f7df8afb73f6104d1a1d",
        "07cfc9c7d25e83a6aa7ab008b24b106cef68c79da4c72436f043bb83112fca08",
    ):
        raise ValueError("For retrospective diagnosis on public catalogs only")
    start = process_time_ns()
    trials = [diagnose(json.loads(line)) for line in inputs.splitlines()[::2]]
    totals = Counter()
    for trial in trials:
        totals.update(trial["counts"])
    print(dict(totals))
    result = dict(
        input=digest, samples=samples.VERIFIER, trials=trials, totals=dict(totals),
        cpu_us=(process_time_ns() - start) // 1000, high_water_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
