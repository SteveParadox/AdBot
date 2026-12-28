"""Grounded objective logic. A graph describes success and never describes a tool call."""

from __future__ import annotations

from collections import Counter
from enum import StrEnum
from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def fingerprint(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class Status(StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    UNKNOWN = "insufficient"
    CONFLICT = "conflict"

    def invert(self):
        if self == Status.SUPPORTED:
            return Status.CONTRADICTED
        if self == Status.CONTRADICTED:
            return Status.SUPPORTED
        return self


Role = Literal["mandatory", "optional", "fields", "coverage", "operand", "eligibility", "intent", "unresolved"]
Origin = Literal["explicit", "necessary", "preference", "heuristic", "assumption", "hypothesis"]
Operation = Literal["atom", "all", "any", "if", "unless", "not"]
Kind = Literal[
    "target",
    "property",
    "relationship",
    "location",
    "time",
    "measure",
    "condition",
    "exclusion",
    "logic",
    "field",
    "quantity",
    "request",
    "unclear",
]
Comparison = Literal["eq", "gt", "ge", "lt", "le"]


class Bound(Record):
    """An exact decimal bound in the original unit. Bind it to its property."""

    comparison: Comparison
    value: str = Field(pattern=r"^-?\d{1,24}(\.\d{1,12})?$")
    unit: str = Field(max_length=48)
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Node(Record):
    source: int = Field(ge=0, le=20)
    start: int = Field(ge=0, le=4000)
    end: int = Field(gt=0, le=4000)
    text: str = Field(min_length=1, max_length=4000)
    role: Role
    kind: Kind
    origin: Origin = "explicit"
    op: Operation = "atom"
    children: tuple[int, ...] = Field((), max_length=32)
    negative: bool = False
    bounds: tuple[Bound, ...] = Field((), max_length=8)
    governed_by: int | None = Field(None, ge=0, le=127, exclude_if=lambda v: v is None)

    @property
    def identifier(self):
        return f"{self.source}:{self.start}-{self.end}:{self.role}"

    @property
    def predicate(self):
        return self.op == "atom" and self.role in {"mandatory", "operand"}


class Problem(Record):
    code: str = Field(pattern=r"^[a-z_]{1,50}$")
    node: int | None = Field(None, ge=0)
    ask: str = Field(default="", max_length=420)


class Parent(Record):
    job: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=1, le=31)
    digest: str = Field(pattern="^[0-9a-f]{64}$")


ROLES = ("mandatory", "optional", "fields", "coverage")


class Evaluator(Record):
    version: Literal[1] = 1
    instruction: str = Field(min_length=1, max_length=4000)
    criteria: tuple[str, ...] = Field((), max_length=20)
    parent: Parent | None = None
    revision: int = Field(ge=1, le=32)
    nodes: tuple[Node, ...] = Field(min_length=1, max_length=128)
    root: int = Field(ge=0, le=127)
    issues: tuple[Problem, ...] = Field((), max_length=32)
    minimum: int | None = Field(None, ge=1, le=1_000_000)
    maximum: int | None = Field(None, ge=1, le=1_000_000)
    exhaustive: bool = False
    syntax: str = Field(pattern=r"^[a-z0-9._-]{1,64}$")

    @model_validator(mode="after")
    def structure(self):
        if self.minimum and self.maximum and self.minimum > self.maximum:
            raise ValueError("Incompatible requested counts")
        if self.revision != (self.parent.revision + 1 if self.parent else 1):
            raise ValueError("Broken evaluator history")
        sources = (self.instruction, *self.criteria)
        depth, usage, ids = [], Counter(), set()
        if self.root >= len(self.nodes) or self.nodes[self.root].role != "eligibility":
            raise ValueError("Missing eligibility operator")
        if sum(n.role == "mandatory" and n.kind == "target" for n in self.nodes) != 1:
            raise ValueError("Identify a single target or group of alternatives")
        if any(not item.strip() or len(item) > 4000 for item in self.criteria):
            raise ValueError("Invalid success criterion")
        for index, node in enumerate(self.nodes):
            if (
                node.source >= len(sources)
                or sources[node.source][node.start : node.end] != node.text
                or node.end > len(sources[node.source])
                or node.identifier in ids
            ):
                raise ValueError("Detached or repeated requirement span")
            ids.add(node.identifier)
            if (
                (node.role == "eligibility") != (index == self.root)
                or (node.role in {"optional", "fields", "intent", "coverage", "unresolved"} and node.op != "atom")
                or (node.negative or node.bounds)
                and not node.predicate
                or node.role == "fields"
                and node.kind != "field"
                or node.role == "mandatory"
                and node.kind in {"field", "unclear", "quantity", "request"}
            ):
                raise ValueError("Inconsistent condition role")
            count = len(node.children)
            if (
                (node.op == "atom" and count)
                or (node.op in ("if", "unless") and count != 2)
                or (node.op == "not" and count != 1)
                or (node.op in ("any", "all") and not count)
                or (node.op == "any" and count < 2)
            ):
                raise ValueError("Malformed logical operator")
            if node.origin != "explicit" and (
                node.role not in ("optional", "unresolved", "eligibility")
                or node.role == "eligibility"
                and node.origin != "necessary"
            ):
                raise ValueError("Unsupported implication")
            for child in node.children:
                if child < 0 or child >= index:
                    raise ValueError("Invalid or cyclic dependency")
                part = self.nodes[child]
                if node.role == "eligibility":
                    if part.role != "mandatory":
                        raise ValueError("An optional condition cannot become a filter")
                elif (
                    part.role != "operand"
                    or part.source != node.source
                    or part.start < node.start
                    or part.end > node.end
                ):
                    raise ValueError("Changed logical scope")
                usage[child] += 1
            if node.governed_by is not None:
                if node.governed_by >= index:
                    raise ValueError("Invalid predicate dependency")
                parent = self.nodes[node.governed_by]
                if (
                    not node.predicate
                    or not parent.predicate
                    or parent.governed_by is not None
                    or parent.role != node.role
                    or parent.source != node.source
                    or parent.end >= node.start
                    or parent.negative != node.negative
                    or parent.kind == "target"
                    or node.kind == "target"
                ):
                    raise ValueError("Unbound predicate")
            for bound in node.bounds:
                if not node.start <= bound.start < bound.end <= node.end:
                    raise ValueError("Unanchored numeric bound")
            depth.append(1 + max((depth[i] for i in node.children), default=0))
        if (
            self.nodes[self.root].op != "all"
            or max(depth) > 8
            or any(usage[i] != int(node.role in ("mandatory", "operand")) for i, node in enumerate(self.nodes))
        ):
            raise ValueError("Dangling, repeated or too deeply nested dependency")
        if any(issue.node is not None and issue.node >= len(self.nodes) for issue in self.issues):
            raise ValueError("Detached uncertainty")
        return self

    def roles(self):
        return {role: [n.text for n in self.nodes if n.role == role] for role in ROLES}

    @property
    def additional_fields(self):
        """Only the intrinsic name is already present on every attributed record."""
        return tuple(k for k in self.roles()["fields"] if k.casefold() not in {"name", "names"})

    @property
    def clarification(self):
        return [issue.ask for issue in self.issues if issue.ask]

    @property
    def atoms(self):
        return tuple(i for i, n in enumerate(self.nodes) if n.predicate)

    @property
    def inquiry(self):
        return next((p.node for p in self.issues if p.code == "polar_inquiry"), None)

    @property
    def target(self):
        return next((node.text for node in self.nodes if node.kind == "target" and node.role == "mandatory"), "")

    @property
    def identity(self):
        return fingerprint(self.model_dump(mode="json"))

    def serialize(self):
        from .syntax import review

        return {
            **self.model_dump(mode="json"),
            "digest": self.identity,
            "roles": self.roles(),
            "proof": {
                "positive": "one fully supported applicable path",
                "negative": "an attributable contradiction on every path",
                "missing": "seek current independent evidence or disclose the gap",
                "completion": "verify coverage, count, required fields and source bindings",
            },
            "diagnostics": self_test(self),
            "reading": review(self),
        }


def combine(op: Operation, parts: tuple[Status, ...]) -> Status:
    """Conjunction, alternatives and material conditions with explicit negative proof."""
    if op == "not":
        return parts[0].invert()
    if op in ("if", "unless"):
        trigger, effect = parts
        return combine("any", (trigger.invert() if op == "if" else trigger, effect))
    if op not in ("all", "any") or not parts:
        raise ValueError("Missing connective or operands")
    decisive = Status.CONTRADICTED if op == "all" else Status.SUPPORTED
    if decisive in parts:
        return decisive
    if Status.CONFLICT in parts:
        return Status.CONFLICT
    if Status.UNKNOWN in parts:
        return Status.UNKNOWN
    return decisive.invert()


def resolve(evaluator: Evaluator, values: dict[int, Status], *, check_scope=True):
    """Evaluate in topological order. Silence never discharges a negative."""
    state = {}
    if set(values).difference(evaluator.atoms) or any(not isinstance(v, Status) for v in values.values()):
        raise ValueError("Evidence outside the evaluator")
    for i, node in enumerate(evaluator.nodes):
        if node.predicate:
            state[i] = values.get(i, Status.UNKNOWN)
        elif node.children:
            state[i] = combine(node.op, tuple(state[j] for j in node.children))
    if check_scope and evaluator.clarification:
        return Status.UNKNOWN
    return state[evaluator.root]


def self_test(evaluator: Evaluator):
    """Construct reachable truth assignments from the graph, never claimed observations."""

    def example(index, verdict, values):
        node = evaluator.nodes[index]
        if node.op == "atom":
            values[index] = verdict
        elif node.op == "not":
            example(node.children[0], verdict.invert(), values)
        elif node.op in ("if", "unless"):
            example(node.children[0], Status.SUPPORTED if node.op == "if" else Status.CONTRADICTED, values)
            example(node.children[1], verdict, values)
        else:
            for child in node.children:
                example(child, verdict, values)

    for verdict in Status:
        values = {}
        example(evaluator.root, verdict, values)
        if resolve(evaluator, values, check_scope=False) != verdict:
            raise ValueError("Evaluator failed a diagnostic assignment")
    supported = {}
    example(evaluator.root, Status.SUPPORTED, supported)
    if resolve(evaluator, {}, check_scope=False) != Status.UNKNOWN:
        raise ValueError("Unsupported empty evaluation")
    pivotal = [
        i
        for i in evaluator.atoms
        if resolve(evaluator, {**supported, i: Status.UNKNOWN}, check_scope=False) != Status.SUPPORTED
    ]
    return {
        "tested_states": len(Status),
        "empty_evidence": "insufficient",
        "removals": len(evaluator.atoms),
        "pivotal_in_example": pivotal,
    }

def gaps_to_support(evaluator: Evaluator, evidence: dict[int, Status]) -> int | None:
    """Number of unresolved atoms on a shortest possible proof.

    This is only a search priority. It predicts neither the answer nor
    the number of pages needed. One observation may settle many questions.
    A new source could also dispute a previously settled condition.
    """
    limit = len(evaluator.nodes) + 1
    costs: dict[int, tuple[int, int]] = {}
    for index, node in enumerate(evaluator.nodes):
        if node.predicate:
            state = evidence.get(index, Status.UNKNOWN)
            if state == Status.SUPPORTED:
                costs[index] = (0, limit)
            elif state == Status.CONTRADICTED:
                costs[index] = (limit, 0)
            else:
                costs[index] = (1, 1)
        elif node.children:
            parts = [costs[i] for i in node.children]
            if node.op == "not":
                yes, no = parts[0]
                costs[index] = (no, yes)
                continue
            if node.op == "if":
                yes, no = parts[0]
                parts[0] = (no, yes)
            supporting, opposing = zip(*parts)
            # As in combine(), a condition is a disjunction once the
            # trigger has been oriented. Disproving it needs both sides.
            if node.op == "all":
                costs[index] = (sum(supporting), min(opposing))
            else:
                costs[index] = (min(supporting), sum(opposing))
    result, _ = costs[evaluator.root]
    return result if result < limit else None
