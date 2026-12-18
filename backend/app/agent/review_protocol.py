"""Closed, immutable evidence messages for the website review specialists."""
from dataclasses import dataclass, field
import hashlib
import json

from ..research.integrity import quantities
from ..research.operands import depends_on_operands


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()).hexdigest()


FIELD_CONTEXT = ("heading", "source_title", "row", "extraction_method", "record_subject")
CELL_CONTEXT = ("table_label", "table_value", "table_owner")


def observed_context(row):
    """Keep pre-cell receipts valid, bind all three new fields together."""
    keys = FIELD_CONTEXT
    if any(key in row for key in CELL_CONTEXT):
        keys += CELL_CONTEXT
    if "table_header" in row:
        keys += ("table_header",)
    return tuple(row.get(k) for k in keys)


def provenance(row):
    """Label/value rows rely on observed field context as well as literal text."""
    return (row.get("step_id"), row.get("url"), row.get("quote"), *observed_context(row))


def publication(claims, evidence):
    """Bind accepted wording and the whole counterevidence set, including uncited rows."""
    selected = [(text, tuple(dict.fromkeys(refs))) for text, refs in claims]
    return digest([selected, [(key, provenance(row)) for key, row in evidence.items()]])


@dataclass(frozen=True, slots=True)
class Assertion:
    number: int
    text: str
    references: tuple[str, ...]
    record_subjects: tuple[str, ...] = ()
    headings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Finding:
    role: str
    claim: int
    problem: str
    evidence: tuple[str, ...]


PROBLEMS = {
    "analyst": "unsupported_detail",
    "critic": "conflicting_observation",
    "researcher": "disputed_attribution",
    "reconciler": "disputed_operand",
}


@dataclass(frozen=True, slots=True)
class Review:
    assertions: tuple[Assertion, ...]
    observations: tuple[tuple[str, str], ...]
    subjects: tuple[str, ...]
    factual: bool
    roles: tuple[str, ...] = field(init=False)
    operands: tuple[tuple[int, tuple[str, ...]], ...] = field(init=False)

    def __post_init__(self):
        # The same numerical assertion needs the same counterevidence
        # check on any route and regardless of how many sources cite it.
        quotes = dict(self.observations)
        roles = ("analyst", "critic")
        operands = {item.number: item.references for item in self.assertions
                    if len(quotes) > 2 and depends_on_operands(item.text, item.references, quotes)}
        object.__setattr__(self, "operands", tuple(operands.items()))
        # Literal mismatches are already checked by the analyst. A long
        # passage goes straight to the metered review, never parsed here.
        for item in self.assertions:
            if item.number in operands:
                continue  # The reconciler already checks both cited measurements in full.
            values = quantities(item.text)
            if values and any(item.text != quotes[key] and
                              (len(quotes[key]) > 256 or values.intersection(quantities(quotes[key])))
                              for key in item.references):
                roles += ("researcher",)
                break
        object.__setattr__(self, "roles", roles + (("reconciler",) if operands else ()))

    def binding(self, claims, verification, evidence):
        """Recompute after asynchronous work to detect changed inputs, including source provenance."""
        return digest([
            self.roles, self.operands, self.factual, self.subjects, verification.model_dump(),
            [(item.number, item.text, item.references, item.record_subjects, item.headings) for item in self.assertions],
            [(claim.text, claim.evidence_ids) for claim in claims],
            [(key, row.get("id"), provenance(row)) for key, row in evidence.items()],
        ])

    def encode(self, role, findings):
        """One entry per assertion. Only indices into this frozen observation set can persist."""
        numbers = {item.number: item.references for item in self.assertions}
        index = {key: position for position, (key, _) in enumerate(self.observations)}
        if role not in self.roles or type(findings) is not list or len(findings) > len(numbers):
            raise ValueError("Invalid specialist response")
        checked = {}
        dependent = dict(self.operands)
        for issue in findings:
            if (type(issue) is not Finding or issue.role != role or issue.problem != PROBLEMS[role]
                    or type(issue.claim) is not int or issue.claim not in numbers or issue.claim in checked
                    or type(issue.evidence) is not tuple or not 1 <= len(issue.evidence) <= 20
                    or any(type(ref) is not str or ref not in index for ref in issue.evidence)
                    or len(set(issue.evidence)) != len(issue.evidence)
                    or (role == "analyst" and issue.evidence != numbers[issue.claim])
                    or (role == "researcher" and issue.claim in dependent)
                    or (role == "reconciler" and (issue.claim not in dependent
                        or set(issue.evidence).intersection(dependent[issue.claim])))):
                raise ValueError("Unbound specialist finding")
            checked[issue.claim] = [index[key] for key in issue.evidence]
        return [checked.get(item.number, []) for item in self.assertions]

    def decode(self, role, rows):
        """Missing, corrupt or out-of-scope messages cannot satisfy verification."""
        if role not in self.roles or type(rows) is not list or len(rows) != len(self.assertions):
            raise ValueError("Incomplete specialist checkpoint")
        findings = []
        for item, entries in zip(self.assertions, rows, strict=True):
            if (type(entries) is not list or len(entries) > 20
                    or any(type(i) is not int or not 0 <= i < len(self.observations) for i in entries)):
                raise ValueError("Invalid specialist checkpoint")
            if entries:
                findings.append(Finding(role, item.number, PROBLEMS[role], tuple(self.observations[i][0] for i in entries)))
        self.encode(role, findings)
        return findings
