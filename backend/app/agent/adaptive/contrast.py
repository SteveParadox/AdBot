"""Local perturbations of one pivotal statement. No edited text becomes a source."""

from decimal import Decimal, localcontext

from .language import tokenize
from .logic import Status
from .predicates import forms, negative
from .quantities import bounds, entails


def outside(value):
    """A literal on the wrong side of the boundary in the requested unit."""
    with localcontext() as ctx:
        ctx.prec = 52
        delta = {"eq": 1, "ge": -1, "gt": 0, "lt": 0, "le": 1}[value.comparison]
        candidate = Decimal(value.value) + delta
        if value.unit.startswith("calendar_") and not 1 <= candidate <= (
            9999 if value.unit == "calendar_year" else 3652059
        ):
            return None
        if candidate.adjusted() >= 24:
            return None
        return value.model_copy(update={"comparison": "eq", "value": format(candidate, "f")})


def _measure(q, text):
    if len(q.amounts) != 1 or q.node.negative:
        return
    limit = q.amounts[0]
    if not limit.unit.isalpha() or limit.unit.startswith("calendar_"):
        return
    seen = bounds(text)
    if len(seen) != 1 or seen[0].comparison != "eq" or entails(q.amounts, seen) != Status.SUPPORTED:
        return
    altered = outside(limit)
    if not altered or Decimal(altered.value) < 0 or seen[0].end != len(text):
        return
    yield "measured_value", seen[0].start, seen[0].end, f"{altered.value} {altered.unit}"


def _possession(q, words):
    if not q.wanted or q.target or q.amounts:
        return
    at = [i for i, w in enumerate(words) if w.value in {"has", "have"}]
    if len(at) != 1 or not at[0] or len(words) - at[0] < 3:
        return
    det = words[at[0] + 1]
    tail = words[at[0] + 2 :]
    if any(negative(w.value) for w in words if w is not det):
        return
    if len(tail) != len(q.wanted) or not all(
        forms(w.value) & terms for w, (_, terms) in zip(tail, q.wanted, strict=True)
    ):
        return
    if det.value in {"a", "an"} and not q.node.negative:
        yield "polarity", det.start, det.end, "no"
    if det.value == "no" and q.node.negative:
        yield "polarity", det.start, det.end, ""


def _conditional(clause, words, questions):
    """Change the consequence while preserving its antecedent."""
    if clause.op != "if":
        return
    q = questions.get(clause.children[1])
    if not q or len(q.words) != 1 or q.node.negative or not q.wanted:
        return
    at = [i for i, w in enumerate(words) if w.value == "if"]
    if len(at) != 1 or at[0] < 2 or any(negative(w.value) for w in words):
        return
    verb = words[at[0] - 1]
    if forms(verb.value) & q.wanted[0][1] and verb.value.endswith("s"):
        yield "rule", verb.start, verb.end, "does not " + q.words[0].raw


def alter(spec, index, decision, checks, questions):
    """Choose one simple isolated witness, preferring a measurement or rule.
    A second source might independently support the fact after the edit.
    """
    pivotal = {c.node for c in checks if c.pivotal}
    candidates = []
    size = sum(len(p.text) for p in index.values())
    for finding in decision.findings:
        n = finding.node
        if n not in pivotal or finding.status != Status.SUPPORTED or len(finding.ids("support")) != 1:
            continue
        q = questions.get(n)
        for edge in finding.references:
            if edge.relation != "support" or edge.reason not in {
                "asserted",
                "count",
                "measured",
                "bound_phrase",
                "conditional_assertion",
            }:
                continue
            item = index[edge.reference]
            if item.role == "field" or item.supersedes:
                continue
            text = item.text[edge.start : edge.end]
            if len(text) > 400:
                continue
            words = tokenize(text)
            if q is None:
                edits = _conditional(spec.nodes[n], words, questions)
            elif q.amounts:
                edits = _measure(q, text)
            else:
                edits = _possession(q, words)
            for change, a, b, replacement in edits:
                if size + len(replacement) - (b - a) > 16_000:
                    continue
                candidates.append(
                    (change == "polarity", n, edge.reference, edge.start + a, edge.start + b, replacement, change)
                )
    if not candidates:
        return None
    _, node, key, start, end, replacement, kind = min(candidates)
    text = index[key].text
    return node, key, kind, text[:start] + replacement + text[end:]
