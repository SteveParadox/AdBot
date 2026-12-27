"""Replayable, bounded evidence. Fact records never confer execution authority."""

from __future__ import annotations

from collections.abc import Iterable
import re
from typing import Literal
import unicodedata
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from .logic import Evaluator, Record, Status, combine, fingerprint

MAX_PASSAGES = 32
MAX_CHARS = 16_000
METHOD = "attributable-clauses-1"


def reporting_day(*parts):
    """A relative reporting date may modify a whole region or a single field."""
    return any(
        re.search(
            r"\b(?:today|yesterday|tomorrow|tonight|now|currently|at present|"
            r"(?:this|last|next|previous|current)\s+(?:morning|afternoon|evening|night|day|week(?:end)?|month|year|"
            r"quarter|season|monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
            s,
            re.I,
        )
        for s in parts
    )


def identity(value: str) -> str:
    """No fuzzy merges, discarded punctuation or confusable folding."""
    return unicodedata.normalize("NFC", " ".join(value.split()))


class Passage(Record):
    """Original observation or tightly bound excerpt. Times are UTC epoch seconds.

    Source, lineage, quality and replacement edges are supplied by observation
    code. Prose cannot set them. A summary can guide a read, never prove a fact.
    """

    subject: str = Field(min_length=1, max_length=512)
    source: str = Field(min_length=1, max_length=4096)
    text: str = Field(min_length=1, max_length=MAX_CHARS)
    heading: str = Field(default="", max_length=512)
    label: str = Field(default="", max_length=160)
    lineage: str = Field(default="", max_length=512)
    step: int = Field(default=0, ge=0)
    observed_at: int = Field(default=0, ge=0)
    valid_from: int | None = Field(default=None, ge=0)
    valid_until: int | None = Field(default=None, ge=0)
    role: Literal["description", "detail", "field", "label", "excerpt", "summary", "history"] = "description"
    quality: Literal["observed", "derived", "uncertain"] = "observed"
    version: int = Field(default=1, ge=1)
    truncated: bool = False
    supersedes: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    binding: str = Field(default="", max_length=64)

    @model_validator(mode="after")
    def valid(self):
        if not all(s.strip() for s in (self.subject, self.source, self.text)):
            raise ValueError("Unbound observation")
        if self.valid_from is not None and self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("Empty validity interval")
        return self

    @property
    def reference(self):
        return fingerprint(self.model_dump(mode="json"))

    @property
    def family(self):
        return identity(self.lineage) or self.source.split("#", 1)[0]

    def obstacle(self, entity: str, now: int):
        if identity(self.subject) != identity(entity) and identity(entity) not in identity(self.text):
            return "attribution"
        if self.quality != "observed" or self.role in ("history", "summary", "label"):
            return "not_observed"
        if self.observed_at > now or self.valid_from is not None and self.valid_from > now:
            return "future"
        if self.valid_until is not None and now >= self.valid_until:
            return "expired"
        if self.truncated:
            return "clipped"
        # Do not carry a deictic assertion over a UTC reporting boundary.
        # A source may supply an even shorter explicit validity interval.
        if now // 86400 != self.observed_at // 86400 and reporting_day(self.text, self.heading, self.label):
            return "expired"
        return None


class Relation(Record):
    """Half-open span within a content-addressed passage. Context stays in the source."""

    reference: str = Field(pattern=r"^[0-9a-f]{64}$")
    start: int = Field(ge=0, le=MAX_CHARS)
    end: int = Field(gt=0, le=MAX_CHARS)
    relation: Literal["support", "opposition", "qualification", "attribution", "supersession", "insufficient"]
    reason: str = Field(pattern=r"^[a-z_]{1,48}$")
    attribution: Literal["speaker", "named_subject", "named_object", "unbound"] = "unbound"


class Finding(Record):
    node: int = Field(ge=0, lt=128)
    condition: str = Field(max_length=64)
    status: Status
    references: tuple[Relation, ...] = Field(max_length=5 * MAX_PASSAGES)
    required_sources: int = Field(ge=1, le=1_000_000)
    reasons: tuple[str, ...] = Field(max_length=32)

    def ids(self, kind):
        return tuple(dict.fromkeys(edge.reference for edge in self.references if edge.relation == kind))


class Gap(Record):
    node: int
    reason: str
    check: Literal["expand", "detail", "independent_source", "check_subject", "clarify", "time"]


class Decision(Record):
    version: Literal[1] = 1
    evaluator_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: int
    entity: str = Field(min_length=1, max_length=512)
    observations: tuple[str, ...] = Field(max_length=MAX_PASSAGES)
    findings: tuple[Finding, ...] = Field(max_length=128)
    status: Status
    citations: tuple[str, ...] = Field(max_length=MAX_PASSAGES)
    gaps: tuple[Gap, ...] = Field(max_length=128)
    reasons: tuple[str, ...] = Field(max_length=64)
    method: str = METHOD
    model_revision: str | None = None
    verification: Literal["proposal", "checked"] = "proposal"

    @property
    def identity(self):
        return fingerprint(self.model_dump(mode="json"))


def observations(passages: Iterable[Passage]) -> dict[str, Passage]:
    by_id = {}
    size = 0
    for index, item in enumerate(passages):
        size += len(item.text)
        if index >= MAX_PASSAGES or size > MAX_CHARS:
            raise ValueError("Evidence capacity reached. Refine the scope.")
        # Revalidate even for a caller holding a model_copy or constructed instance.
        record = Passage.model_validate(item.model_dump(mode="python"))
        by_id[record.reference] = record
    return by_id


def _retired(index, entity, now):
    """An explicit versioned replacement from the same publisher is required.

    A later read, a different URL or a page saying 'superseded' is insufficient.
    Keep the replaced source and its identifier for replay, including after expiry.
    """
    retired = set()
    for p in index.values():
        if not p.supersedes or not (old := index.get(p.supersedes)):
            continue
        if (
            p.family == old.family
            and not p.truncated
            and p.version > old.version
            and p.observed_at >= old.observed_at
            and identity(old.subject) == identity(entity)
            and identity(p.subject) == identity(entity)
            and p.obstacle(entity, now) in (None, "expired")
        ):
            retired.add(p.supersedes)
    return retired


def _distinct(references, sources, edges):
    """Require a known distinct provenance for explicit corroboration counts.

    Separate hosts cannot establish independence. Also collapse exact text,
    fragments, repeated renders and inconsistent lineage claims on one source.
    """
    groups = []
    snippets = {
        edge.reference: sources[edge.reference].text[edge.start : edge.end]
        for edge in edges
        if edge.relation == "support"
    }
    for key in sorted(references):
        row = sources[key]
        try:
            origin = urlsplit(row.source).hostname
        except ValueError:
            continue
        body = "".join(c for c in row.text.casefold() if c.isalnum())
        claim = "".join(c for c in snippets[key].casefold() if c.isalnum())
        if not identity(row.lineage) or not origin or not body or not claim:
            continue
        try:
            host = origin.rstrip(".").encode("idna")
        except UnicodeError:
            continue
        if not host:
            continue
        # Collapse connected components. A bridge can share a publisher
        # with one source and a quotation with another. First-fit selection
        # would let a different retrieval order manufacture independence.
        tokens = {("host", host), ("body", body), ("claim", claim), ("family", row.family)}
        connected = [g for g in groups if not g[1].isdisjoint(tokens)]
        groups = [g for g in groups if g not in connected]
        groups.append((min([key, *(g[0] for g in connected)]), tokens.union(*(g[1] for g in connected))))
    return tuple(sorted(g[0] for g in groups))


def _finding(index, n, node, edges, required):
    agreed = tuple(dict.fromkeys(r.reference for r in edges if r.relation == "support"))
    opposed = tuple(dict.fromkeys(r.reference for r in edges if r.relation == "opposition"))
    reasons = {r.reason for r in edges if r.relation not in ("support", "opposition")}
    if agreed and opposed:
        state = Status.CONFLICT
        reasons.add("conflict")
    elif (agreed or opposed) and reasons & {"objection", "clipped", "context"}:
        state = Status.UNKNOWN
    elif opposed:
        state = Status.CONTRADICTED
    elif agreed and (required == 1 or len(_distinct(agreed, index, edges)) >= required):
        state = Status.SUPPORTED
    else:
        state = Status.UNKNOWN
        if agreed:
            reasons.add("independence")
        elif not reasons:
            reasons.add("missing")
    return Finding(
        node=n,
        condition=node.identifier,
        status=state,
        references=tuple(edges),
        required_sources=required,
        reasons=tuple(sorted(reasons)),
    )


def conclusion(spec: Evaluator, statuses):
    """Trace one sufficient proof or all gaps. A rule is not an observation of its trigger."""
    if not set(spec.atoms) <= statuses.keys() or any(
        type(i) is not int
        or i < 0
        or i >= len(spec.nodes)
        or not (spec.nodes[i].predicate or spec.nodes[i].op in {"if", "unless"})
        or not isinstance(s, Status)
        for i, s in statuses.items()
    ):
        raise ValueError("Finding is not attached to a testable condition")
    values = dict(statuses)
    paths = {n: (n,) for n in statuses}
    for i, node in enumerate(spec.nodes):
        if not node.children:
            continue
        parts = tuple(values[j] for j in node.children)
        values[i] = combine(node.op, parts)
        if node.op == "if":
            parts = (parts[0].invert(), parts[1])
        winner = Status.CONTRADICTED if node.op == "all" else Status.SUPPORTED
        if node.op != "not" and winner in parts:
            paths[i] = paths[node.children[parts.index(winner)]]
        else:
            paths[i] = tuple(k for j in node.children for k in paths[j])
        assertion = statuses.get(i)
        if assertion in {Status.SUPPORTED, Status.CONFLICT}:
            if assertion == Status.CONFLICT or values[i] in {Status.CONTRADICTED, Status.CONFLICT}:
                values[i] = Status.CONFLICT
                paths[i] = (*paths[i], i)
            else:
                values[i] = assertion
                paths[i] = (i,)
        elif assertion == Status.CONTRADICTED and parts[0] == Status.CONTRADICTED:
            # Direct denial of a conditional effect is decisive only when
            # its precondition actually holds. Otherwise do not invent it.
            if parts[1] in {Status.CONFLICT, Status.SUPPORTED}:
                values[i] = Status.CONFLICT
                paths[i] = (*paths[i], *paths[node.children[0]], i)
            else:
                values[i] = Status.CONTRADICTED
                paths[i] = (*paths[node.children[0]], i)
    return (Status.UNKNOWN if spec.clarification else values[spec.root]), tuple(dict.fromkeys(paths[spec.root]))


def _gap(finding):
    for reason, action in (
        ("conflict", "independent_source"),
        ("clipped", "expand"),
        ("attribution", "check_subject"),
        ("independence", "independent_source"),
        ("expired", "time"),
        ("future", "time"),
        ("historical", "time"),
        ("conditional", "detail"),
        ("context", "expand"),
    ):
        if reason in finding.reasons:
            return Gap(node=finding.node, reason=reason, check=action)
    return Gap(node=finding.node, reason=finding.reasons[0] if finding.reasons else "missing", check="detail")


def decide(spec, entity, index, findings):
    by_node = {f.node: f for f in findings}
    states = {i: f.status for i, f in by_node.items()}
    state, used = conclusion(spec, states)
    refs, gaps, reasons = [], [], set()
    for n in used:
        finding = by_node[n]
        for kind in ("support", "opposition"):
            choices = finding.ids(kind)
            if not choices:
                continue
            if kind == "support" and finding.required_sources > 1:
                refs.extend(_distinct(choices, index, finding.references)[: finding.required_sources] or choices[:1])
            else:
                refs.append(next((k for k in choices if k in refs), choices[0]))
        if finding.status in (Status.UNKNOWN, Status.CONFLICT):
            gaps.append(_gap(finding))
            reasons.update(finding.reasons)
            if "objection" in finding.reasons:
                refs.extend(e.reference for e in finding.references if e.reason == "objection")
            if not (finding.ids("support") or finding.ids("opposition")):
                refs.extend(finding.ids("qualification")[:1])
    if state == Status.CONFLICT and "conflict" not in reasons:
        reasons.add("conflict")
        gaps.append(Gap(node=spec.root, reason="conflict", check="independent_source"))
    if spec.clarification:
        gaps.insert(0, Gap(node=spec.root, reason="scope", check="clarify"))
        reasons.add("scope")
    return Decision(
        evaluator_digest=spec.identity,
        revision=spec.revision,
        entity=entity,
        observations=tuple(index),
        findings=tuple(findings),
        status=state,
        citations=tuple(dict.fromkeys(refs)),
        gaps=tuple(gaps),
        reasons=tuple(sorted(reasons)),
    )


class Assessment:
    """A single evaluation scope. Only keep derived observations for this entity.

    No global cache of user data. A new instruction, subject or worker starts
    from raw evidence. A correction invalidates a finding without erasing history.
    """

    def __init__(self, spec: Evaluator, entity: str):
        from .predicates import questions

        if not identity(entity) or len(entity) > 512:
            raise ValueError("Missing observation subject")
        self.spec = spec
        self.entity = entity
        self.questions = questions(spec)
        self._parts = {}
        self._findings = {}

    def read(self, passages, *, now: int) -> Decision:
        from .assertions import analyze

        if type(now) is not int or now < 0:
            raise ValueError("Missing observation clock")
        index = observations(passages)
        retired = _retired(index, self.entity, now)
        parts = {}
        for key, item in index.items():
            obstacle = "superseded" if key in retired else item.obstacle(self.entity, now)
            if obstacle:
                role = {"attribution": "attribution", "superseded": "supersession"}.get(obstacle, "insufficient")
                edge = Relation(reference=key, start=0, end=len(item.text), relation=role, reason=obstacle)
                parts[key] = (obstacle, {n: (edge,) for n in self.questions})
            elif key in self._parts and self._parts[key][0] is None:
                parts[key] = self._parts[key]
            else:
                if self.spec.inquiry is None:
                    sections = analyze(self.spec, self.questions, self.entity, item, key)
                else:
                    from .inquiry import literal

                    node = self.spec.inquiry
                    sections = {node: literal(self.spec.nodes[node], self.entity, item, key)}
                parts[key] = (None, sections)
        from .joins import unresolved

        findings = {}
        for n, q in self.questions.items():
            edges = tuple(r for _, results in parts.values() for r in results.get(n, ()))
            edges += unresolved(index, parts, self.entity, n, q, edges, self.spec.target)
            cached = self._findings.get(n)
            findings[n] = (
                cached
                if cached and cached.references == edges
                else _finding(index, n, self.spec.nodes[n], edges, q.independent)
            )
        self._parts = parts
        self._findings = findings
        return decide(self.spec, self.entity, index, tuple(findings.values()))


def assess(spec: Evaluator, entity: str, passages, *, now: int) -> Decision:
    return Assessment(spec, entity).read(passages, now=now)


def verify(spec, entity, passages, decision, *, now):
    """Recompute from the caller's original, trusted observations even on replay."""
    try:
        by_id = observations(passages)
        if decision.entity != entity or decision.evaluator_digest != spec.identity:
            return False
        if any(k not in by_id or by_id[k].obstacle(entity, now) for k in decision.citations):
            return False
        for finding in decision.findings:
            if spec.nodes[finding.node].identifier != finding.condition:
                return False
            for edge in finding.references:
                if not (edge.reference in by_id and 0 <= edge.start < edge.end <= len(by_id[edge.reference].text)):
                    return False
        expected = assess(spec, entity, by_id.values(), now=now)
        return expected == decision
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return False
