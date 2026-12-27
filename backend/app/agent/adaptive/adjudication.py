"""Resolve attributable differences, test pivotal facts and suggest where to read next."""

from __future__ import annotations


from typing import Literal

from .contrast import alter, outside
from .critical import Reading, critique
from .evidence import Decision, _finding, assess, decide, observations
from .logic import Evaluator, Record, Status
from .evidence import conclusion
from .predicates import questions
from .quantities import entails

_DECISIVE = (Status.SUPPORTED, Status.CONTRADICTED)


class Intervention(Record):
    """An intervention on one truth value. Never appended to a passage or a label."""

    node: int
    absent: Status
    reversed: Status
    pivotal: bool


class Control(Record):
    change: Literal["actor", "quantity", "time", "presentation", "measured_value", "polarity", "rule"]
    node: int | None = None
    expected: Status
    observed: Status


class Judgment(Record):
    initial: Reading
    supporting: Decision
    decision: Decision
    checks: tuple[Intervention, ...]
    controls: tuple[Control, ...]
    seek: tuple[int, ...]
    challenged: bool

    def summary(self):
        return dict(
            version=1,
            primary=self.supporting.status.value,
            initial=self.initial.initial.status.value,
            digest=self.initial.initial.identity,
            objections=[o.model_dump(mode="json") for o in self.initial.objections],
            seek=list(self.seek),
            checks=len(self.checks),
            pivotal=[c.node for c in self.checks if c.pivotal],
            controls=[c.model_dump(mode="json") for c in self.controls],
            conclusion=self.decision.identity,
        )


def _replacement(index, edge, finding):
    """One publisher can explicitly disavow an individual assertion.

    In a conflict require a new, individually attributable replacement
    immediately following the withdrawal. The reader retains only one edge
    of each sign, so never use this rule to discard other intervening or
    trailing text, or choose between different sources.
    """
    from .language import tokenize, LOGICAL

    source = index[edge.reference].text
    # Only the specific span supplied by the discourse reader can
    # be removed. An earlier affirmative or adverse witness remains
    # in the evidence union. Ambiguous references carry an objection.
    if edge.reason != "retraction":
        return False
    return any(
        r.reference == edge.reference
        and r.attribution == "named_subject"
        and r.relation in {"support", "opposition"}
        and r.reason == "whole_predicate"
        and r.start > edge.end
        and not source[edge.end : r.start].strip(" .\t\r\n")
        and all(
            t.value not in LOGICAL | {"but", "yet", "or", "nor", "except"} and t.value.isalpha()
            for t in tokenize(source[r.start : r.end])
        )
        and not source[r.end :].strip(" .\t\r\n")
        for r in finding.references
    )


def _combine(spec, index, base, other):
    """Union factual relations, never scores. Same source, same relation counts once."""
    merged = []
    if (
        base.entity != other.entity
        or base.observations != tuple(index)
        or base.observations != other.observations
        or base.evaluator_digest != other.evaluator_digest
        or spec.identity != base.evaluator_digest
    ):
        raise ValueError("Assessments use different contexts")
    for a, b in zip(base.findings, other.findings[: len(base.findings)], strict=True):
        if a.node != b.node or a.condition != b.condition or a.required_sources != b.required_sources:
            raise ValueError("Mismatched requirement")
        if not b.references and not any(
            a.node in spec.nodes[f.node].children for f in other.findings[len(base.findings) :]
        ):
            merged.append(a)
            continue
        edges = {}
        counts = {(r.reference, r.start, r.end) for r in b.references if r.reason in {"bound_phrase", "argument_scope"}}
        # An explicitly bound conditional is evidence about the rule. A
        # denial of its effect is not a denial of its precondition.
        counts.update(
            (r.reference, r.start, r.end)
            for rule in other.findings[len(base.findings) :]
            if a.node in spec.nodes[rule.node].children
            for r in rule.references
            if r.reason == "conditional_assertion"
        )
        # A grammatical retraction may withdraw support on that span.
        # It is not authoritative version history and cannot resolve a
        # conflict in favor of either side.
        withdrawn = [
            e
            for e in b.references
            if e.reason == "retraction" and (a.status != Status.CONFLICT or _replacement(index, e, b))
        ]
        for e in (*a.references, *b.references):
            if e.reason != "retraction" and any(
                e.reference == w.reference and e.start < w.end and e.end > w.start for w in withdrawn
            ):
                continue
            # Full measurements and scoped exceptions can resolve
            # a fragmentary objection on that exact span only.
            # A separate clause or another source retains its challenge.
            if e.reason == "objection" and (
                (e.reference, e.start, e.end) in counts
                or any(
                    r.reference == e.reference and r.reason == "joint_denial" and r.start <= e.start < e.end <= r.end
                    for r in b.references
                )
            ):
                continue
            key = (e.reference, e.relation)
            # Multiple qualifiers can coexist in one passage. Never let a
            # benign qualifier erase a later counterexample (or the reverse).
            if key not in edges or e.reason in {"context", "objection", "clipped"}:
                edges[key] = e
        merged.append(_finding(index, a.node, spec.nodes[a.node], tuple(edges.values()), a.required_sources))
    for relation in other.findings[len(base.findings) :]:
        if spec.nodes[relation.node].op not in ("if", "unless"):
            raise ValueError("Unexpected assertion outside a conditional rule")
        merged.append(relation)
    return decide(spec, base.entity, index, merged)


def _investigate(spec, findings):
    """Cheapest still-open way to establish either side of the expression.

    One unit per unresolved atom. Proving both sides of an alternative false
    costs two probes. Proving one side true can suffice. The tree has no
    aliases, so no repeated cost from shared subtrees.
    """
    by_node = {f.node: f.status for f in findings}

    def path(n, wanted):
        term = spec.nodes[n]
        if term.predicate or n in by_node and by_node[n] in {Status.SUPPORTED, Status.CONFLICT}:
            state = by_node[n]
            if state in _DECISIVE:
                return () if state == wanted else None
            return (n,)
        if term.op == "not":
            return path(term.children[0], wanted.invert())
        branches = [
            path(child, wanted.invert() if term.op == "if" and i == 0 else wanted)
            for i, child in enumerate(term.children)
        ]
        need_all = (term.op == "all") == (wanted == Status.SUPPORTED)
        if need_all:
            return None if None in branches else tuple(n for branch in branches for n in branch)
        return min((b for b in branches if b is not None), key=len, default=None)

    return min((x for state in _DECISIVE if (x := path(spec.root, state))), key=len, default=())


def _probe(spec, decision):
    states = {f.node: f.status for f in decision.findings}
    for n, value in states.items():
        omit = conclusion(spec, {**states, n: Status.UNKNOWN})[0]
        opposite = conclusion(spec, {**states, n: value.invert() if value in _DECISIVE else Status.CONTRADICTED})[0]
        yield Intervention(
            node=n,
            absent=omit,
            reversed=opposite,
            pivotal=(value in _DECISIVE and (omit != decision.status or opposite != decision.status)),
        )


def _boundary(q):
    """Choose a point violating an inclusive or exclusive bound in its own units."""
    if len(q.amounts) != 1 or q.node.negative:
        return None
    value = q.amounts[0]
    if not (probe := outside(value)):
        return None
    return Control(
        change="time" if value.unit.startswith("calendar_") else "quantity",
        expected=Status.CONTRADICTED,
        observed=entails(q.amounts, (probe,)),
    )


def _roles(spec, entity, facts, now, reader=None, *, index=None, existing=None):
    # The first reader can see the whole instruction and the permitted evidence,
    # including contrary passages. It never receives a draft, score, summary or label.
    initial = critique(spec, entity, facts, now=now)
    draft = existing
    if draft is None:
        draft = assess(spec, entity, facts, now=now) if reader is None else reader.read(facts, now=now)
    return initial, draft, _combine(spec, observations(facts) if index is None else index, draft, initial.initial)


def _shadow(index, alter):
    # Rebuild correction links when the modified text changes the key of
    # its predecessor. Keep the original insertion order for the readers.
    mapped = {}

    def project(key):
        if key not in mapped:
            item = index[key]
            fields = alter(item)
            if item.supersedes in index:
                fields["supersedes"] = project(item.supersedes).reference
            mapped[key] = item.model_copy(update=fields)
        return mapped[key]

    return tuple(project(key) for key in index)


def _sensitivity(spec, entity, index, now, decision, checks):
    """At most three additional evidence reads on private transient projections."""
    by_node = questions(spec)
    for c in checks:
        if c.pivotal and c.node in by_node and (test := _boundary(by_node[c.node])):
            yield test.model_copy(update={"node": c.node})
    if decision.status not in _DECISIVE:
        return
    if update := alter(spec, index, decision, checks, by_node):
        node, key, kind, text = update
        copies = _shadow(index, lambda p: {"text": text} if p is index[key] else {})
        alternative = _roles(spec, entity, copies, now)[2]
        changed = next((f.status for f in alternative.findings if f.node == node), Status.UNKNOWN)
        yield Control(change=kind, node=node, expected=Status.CONTRADICTED, observed=changed)
    # No actor identity is deliberately shared with the observed entity.
    rival = "∅" if entity != "∅" else "∅∅"
    copies = _shadow(index, lambda p: {"subject": rival, "text": p.text.replace(entity, rival)})
    if all(p.obstacle(entity, now) for p in copies):
        observed = _roles(spec, entity, copies, now)[2].status
        yield Control(change="actor", expected=Status.UNKNOWN, observed=observed)
    if sum(len(p.text) for p in index.values()) + len(index) <= 16_000:
        altered = _shadow(index, lambda p: {"text": " " + p.text})
        observed = _roles(spec, entity, altered, now)[2].status
        yield Control(change="presentation", expected=decision.status, observed=observed)


def review(
    spec: Evaluator, entity: str, passages, *, now: int, counterfactual: bool = True, reader=None, force_challenge=False
) -> Judgment:
    if spec is not None and reader is not None and (reader.spec != spec or reader.entity != entity):
        raise ValueError("Cannot reuse a reader with a different task or entity")
    return _review_index(spec, entity, observations(passages), now, reader, counterfactual, force_challenge)


def _review_index(spec, entity, index, now, reader, counterfactual, force_challenge, existing=None):
    # Reuse only an assessment made under this invocation's validated index.
    # Counterfactuals below always have their own readings.
    initial, draft, decision = _roles(spec, entity, tuple(index.values()), now, reader, index=index, existing=existing)
    challenge = bool(
        counterfactual
        and (
            force_challenge
            or len(spec.atoms) > 2
            or initial.objections
            or decision.status == Status.CONFLICT
            or initial.initial.status != draft.status
            or any(q.bounds or q.negative for q in spec.nodes)
        )
    )
    checks = tuple(_probe(spec, decision)) if challenge else ()
    controls = tuple(_sensitivity(spec, entity, index, now, decision, checks)) if challenge else ()
    affected = {c.node for c in controls if c.expected != c.observed}
    if affected:
        # A failed invariant is a reason to investigate, never new contrary evidence.
        retained = []
        for f in decision.findings:
            if (None in affected or f.node in affected) and f.status in _DECISIVE:
                f = f.model_copy(update={"status": Status.UNKNOWN, "reasons": ("unstable",)})
            retained.append(f)
        decision = decide(spec, entity, index, retained)
    seek = ()
    if decision.gaps and not spec.clarification:
        seek = _investigate(spec, decision.findings) if challenge else tuple(g.node for g in decision.gaps)
    decision = decision.model_copy(update={"method": "pivotal-review-1" if challenge else "source-review-1"})
    return Judgment(
        initial=initial,
        supporting=draft,
        decision=decision,
        checks=checks,
        controls=controls,
        seek=seek,
        challenged=challenge,
    )


def verify_review(spec, entity, passages, judgment, *, now: int, counterfactual: bool = True, force_challenge=False):
    """A reviewer or model's original declaration is never an input to the second read."""
    try:
        index = observations(passages)
        if any(k not in index or index[k].obstacle(entity, now) for k in judgment.decision.citations):
            return False
        return judgment == review(
            spec, entity, index.values(), now=now, counterfactual=counterfactual, force_challenge=force_challenge
        )
    except (ValueError, KeyError, AttributeError, IndexError, TypeError):
        return False
