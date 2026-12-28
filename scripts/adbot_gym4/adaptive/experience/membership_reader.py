"""Component measurement. Standard input contains neither labels nor case identifiers."""

import json
import sys
from types import SimpleNamespace

sys.path.insert(0, sys.argv[1])

from app.agent.adaptive import inventory, learning, samples
from app.agent.adaptive.evidence import Assessment
from app.agent.adaptive.logic import fingerprint
from app.agent.adaptive.requirements import compile_request


def outline(origin, target, name, text, heading, label, items):
    from app.agent.adaptive.observe import inventory as observe

    def node(k, *c, **attributes):
        return dict(k=k, c=list(c), block=k != "a", **attributes)

    article = node(
        "article",
        node("h2", node("a", name, href=target)),
        node("p", text),
        node("h3", label),
        node("ul", *(node("li", item) for item in items)),
    )
    tree = node("body", node("main", node("h1", heading), article))
    return observe(
        dict(tree=tree, url=origin, reasons=[]),
        source=origin,
        generation=1,
        limit=40,
        safe=lambda value: value,
    )


def inspect(payload):
    goal, name, text, heading, key, value, *notes = payload
    try:
        spec = compile_request(goal)
    except ValueError:
        return ["rejected", False]
    if spec.issues:
        return ["ambiguous", False]
    origin = "https://evaluation.invalid/"
    target = origin + "profile"
    source = SimpleNamespace(
        step=1,
        at=1,
        usable=True,
        url=origin,
        read=dict(heading=heading, truncated=False),
    )
    card = dict(
        name=name,
        text=text,
        quote=f"{name} {text}",
        fields={},
        links=[target],
        role="article",
        truncated=False,
        offsets={},
        binding=fingerprint(payload),
    )
    if notes:
        view = outline(origin, target, name, text, heading, *notes)
        if view["truncated"] or view["uncertain"] or len(view["rows"]) != 1:
            return ["unknown", False]
        card = view["rows"][0]
        if card["name"] != name or card["links"] != [target]:
            return ["unknown", False]
        source.read = view
    detail = SimpleNamespace(
        step=2,
        at=2,
        usable=True,
        url=target,
        read=dict(heading=name, truncated=False),
    )
    row = dict(
        name=name,
        text="",
        quote=f"{name} {key} {value}",
        fields={key: value},
        links=[],
        role="profile",
        truncated=False,
        offsets={key: len(name) + len(key) + 2},
        binding=fingerprint([name, key, value]),
    )
    parts = [(source, card), (detail, row)]
    entry = inventory.describe(spec, name, parts, Assessment(spec, name))
    scope = learning.Cohort(
        "local", "reader", "component", spec.identity, fingerprint({})
    )
    item = samples.summary(name, parts)
    accepted = samples.observation(
        scope, spec, samples.requirements(spec), item, parts, entry, 2
    )
    return [entry["classification"], bool(accepted and accepted.positive)]


print(json.dumps([inspect(item) for item in json.load(sys.stdin)]))
