"""Post-disclosure counterfactual. Never use extra sentences for grading the original catalog."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from app.agent.adaptive.contract import projection
from app.agent.adaptive.evidence import Passage
from app.agent.adaptive.logic import Status
from app.agent.adaptive.reasoning import resolve
from app.agent.adaptive.requirements import compile_request
from .capacity import SITE
from .diagnose import Markup
from .third.intervention import PANEL_SHA256, statements


def contrast(d):
    goal = d["objective"]
    spec = compile_request(goal)
    unresolved = projection(spec, {}, ["capacity.invalid"])["ambiguities"]
    listing = Markup(d["html"])
    [title] = listing.tags["h1"]
    counts = Counter()
    identities = []
    paths = listing.paths
    assert len(paths) == len(set(paths)) == 200
    for name, text, url in zip(listing.tags["h2"], listing.tags["p"][1:], paths, strict=True):
        page = Markup(d["details"][url])
        assert page.tags["h1"] == [name]
        [label] = page.tags["dt"]
        [value] = page.tags["dd"]
        facts = [
            Passage(source=SITE, subject=name, text=text, heading=title, role="description", step=1, observed_at=1),
            Passage(source=SITE + "detail", subject=name, text=value, label=label, heading=name, role="field",
                    step=2, observed_at=2),
        ]
        outcomes = []
        for record in (None, *statements(goal, name)):
            extra = [] if not record else [
                Passage(source="https://other.invalid/", subject=name, text=record, role="detail", step=3, observed_at=3)
            ]
            outcome = resolve(spec, name, facts + extra, now=3).decision
            found = {spec.nodes[f.node].kind: f.status for f in outcome.findings}
            outcomes.append((outcome.status, found.get("target"), found.get("measure")))
        assert d["gold"][url]["name"] == name
        yes = d["gold"][url]["match"]
        expected = Status.SUPPORTED if yes else Status.CONTRADICTED
        identities.append([name, outcomes])
        counts["cases"] += 1
        counts["positive"] += yes
        for j, key in enumerate(("plain", "affirmative", "denied")):
            decision, target, measure = outcomes[j]
            counts[key + "_supported"] += decision == Status.SUPPORTED
            counts[key + "_unsupported"] += decision == Status.SUPPORTED and (j == 2 or not yes)
            counts[key + "_correct"] += decision == (expected if j != 2 else Status.CONTRADICTED)
            counts[key + "_target"] += target == (Status.SUPPORTED if j != 2 else Status.CONTRADICTED)
            counts[key + "_measure"] += measure == expected
        if yes:
            counts["directions"] += outcomes[1][0] == Status.SUPPORTED and outcomes[2][0] == Status.CONTRADICTED
    return dict(domain=d["domain"], scope_issues=len(unresolved), totals=dict(counts), outcomes=identities)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    data = args.panel.read_bytes()
    if sha256(data).hexdigest() != PANEL_SHA256:
        raise ValueError("Not a released diagnostic catalog")
    studies = []
    totals = Counter()
    for line in data.splitlines()[::2]:
        studies.append(contrast(json.loads(line)))
        totals.update(studies[-1]["totals"])
        print(len(studies), studies[-1]["totals"]["affirmative_correct"], flush=True)
    output = dict(sha256=PANEL_SHA256, totals=dict(totals), studies=studies)
    args.result.write_text(json.dumps(output, separators=(",", ":"), sort_keys=True) + "\n")
    print(dict(totals))
