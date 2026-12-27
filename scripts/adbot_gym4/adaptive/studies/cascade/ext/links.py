"""Span checks, context construction and diagnostic citation decisions."""

import re

import numpy as np

from app.agent.adaptive import propositions, requirements
from scripts.adbot_gym4.adaptive.studies.nli.calibration import calibrated
from scripts.adbot_gym4.adaptive.studies.nli.predict import LABELS
from scripts.adbot_gym4.adaptive.studies.nli.proposals import observable
from scripts.adbot_gym4.frozen import canonical, digest

from ..infer import LIMIT
from ..policy import inspect, qualified, terms, winner

ARMS = ("base", "joint", "review", "signed", "agreement", "recall")
TRIM = {"signed", "agreement", "recall"}


def mention(name, text, names):
    if len(name) < 2 or not any(c.isupper() for c in name):
        return None

    def spans(s):
        pattern = r"(?<![\w-])" + re.escape(s) + r"(?![\w-])"
        return [m.span() for m in re.finditer(pattern, text)]

    longer = [s for s in names if name != s and name in s]
    for a, b in spans(name):
        if not any(start <= a and b <= end for s in longer for start, end in spans(s)):
            return a, b
    return None


def bindings(row):
    """Keep exact speakers. A citation to a dependent record requires its anchor."""
    entity, records = row["entity"], row["passages"]
    if (
        row != observable(row)
        or not entity.strip()
        or not 0 < len(row["objective"].strip()) <= 4000
        or not 0 < len(records) <= LIMIT["max_passages"]
        or sum(len(p["text"]) for p in records) > LIMIT["max_text"]
        or any(not p["subject"].strip() or not p["text"].strip() for p in records)
    ):
        raise ValueError("Invalid observation")
    names = {entity, *(p["subject"] for p in records)}
    roots = {}
    for i, p in enumerate(records):
        if p["subject"] == entity:
            roots[i] = ("direct", i, (0, len(entity)))
        elif match := mention(entity, p["text"], names):
            roots[i] = ("named", i, match)
    paths = roots.copy()
    for i, p in enumerate(records):
        if i in roots:
            continue
        for j in roots:
            if match := mention(p["subject"], records[j]["text"], names):
                paths[i] = ("reference", j, match)
                break
    return [
        dict(index=i, kind=k, parent=j, start=a, end=b, source=digest(canonical(records[i])))
        for i, (k, j, (a, b)) in sorted(paths.items())
    ]


def closed(links, refs):
    parents = {item["index"]: item["parent"] for item in links}
    return bool(refs) and all(i in parents and parents[i] in refs for i in refs)


def validate(row, links, refs, label, gaps=()):
    if (
        links != bindings(row)
        or refs != sorted(set(refs))
        or any(type(i) is not int or not 0 <= i < len(row["passages"]) for i in refs)
    ):
        raise ValueError("Changed or invalid citation")
    if label not in LABELS or label != "unknown" and not closed(links, refs):
        raise ValueError("Missing source or anchor")
    if sorted(set(refs) - {b["index"] for b in links}) != list(gaps):
        raise ValueError("Unmarked attribution gap")
    for b in links:
        source, anchor = row["passages"][b["index"]], row["passages"][b["parent"]]
        field = "subject" if b["kind"] == "direct" else "text"
        name = source["subject"] if b["kind"] == "reference" else row["entity"]
        if anchor[field][b["start"] : b["end"]] != name:
            raise ValueError("Invalid literal span")


def groups(links):
    refs = [b["index"] for b in links]
    for kind in ("direct", "named"):
        left = [b["index"] for b in links if b["kind"] == kind]
        if 0 < len(left) < len(refs):
            return left, [i for i in refs if i not in left]
    cut = len(refs) // 2
    return refs[:cut], refs[cut:]


def checks(row, links):
    refs = [b["index"] for b in links]
    direct = [b["index"] for b in links if b["kind"] == "direct"]
    premise = "\n".join(row["passages"][i]["text"] for i in refs)
    objective = row["objective"]
    original = inspect(row, {"refs": direct, "mismatches": []})
    try:
        if not direct:
            requirements.compile_request(objective)
        hold = qualified(objective, premise)
    except (ArithmeticError, ValueError):
        hold = True
    return dict(
        qualified=hold or original.get("qualified", False),
        proof=original.get("proof"),
        related=bool(terms(propositions.hypothesis(objective)) & terms(premise)),
    )


def logits(trace, key):
    return np.asarray(trace["calls"][trace.get("aliases", {}).get(key, key)]["z"])


def decide(trace, fit, arm, flags):
    if arm not in ARMS:
        raise ValueError("Unknown control")
    full = ["base"] if arm == "base" else ["small", "base"]
    votes = [winner(logits(trace, k)) for k in full]
    p = np.mean([calibrated(logits(trace, k)[None, :], fit[k])[0] for k in full], axis=0)
    y = int(p[1] > p[0])
    accepted = y in votes and p[1] != p[0] and p[y] >= (0.45, 0.30)[y]
    if arm == "agreement":
        accepted = accepted and votes[0] == votes[1]
    if arm == "recall" and set(votes) == {1, 2}:
        y, accepted = 1, True
    used = list(full)
    if arm not in ("base", "joint") and "left" in trace["calls"]:
        used.extend(k for k in ("left", "right") if k in trace["calls"])
        if 1 - y in {winner(logits(trace, k)) for k in ("left", "right")}:
            accepted = False
    if flags["qualified"] or flags["proof"] == LABELS[1 - y] or y == 0 and not flags["related"]:
        accepted = False
    return (LABELS[y] if accepted else "unknown"), used


def narrow(links, trace, label):
    refs = [b["index"] for b in links]
    if label == "unknown" or len(refs) < 2:
        return refs
    y = LABELS.index(label)
    full = logits(trace, "base")

    def margin(z):
        return z[y] - np.logaddexp.reduce(np.delete(z, y))

    if winner(full) == y:
        for key, other, keep in zip(("left", "right"), ("right", "left"), groups(links), strict=True):
            part = logits(trace, key)
            if (
                winner(part) == y
                and winner(logits(trace, other)) == 2
                and margin(part) >= margin(full)
                and closed(links, keep)
            ):
                return keep
    return refs
