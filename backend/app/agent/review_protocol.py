"""Closed, immutable evidence messages for the website review specialists."""
from dataclasses import dataclass
import hashlib
import json


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()).hexdigest()


def publication(claims, evidence):
    """Bind accepted wording, citation order and every cited source to this review."""
    selected = [(text, tuple(dict.fromkeys(refs))) for text, refs in claims]
    ids = sorted({ref for _, refs in selected for ref in refs})
    return digest([selected, [(key, evidence[key].get("step_id"), evidence[key].get("url"), evidence[key]["quote"])
                              for key in ids]])


@dataclass(frozen=True, slots=True)
class Assertion:
    number: int
    text: str
    references: tuple[str, ...]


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
}


@dataclass(frozen=True, slots=True)
class Review:
    assertions: tuple[Assertion, ...]
    observations: tuple[tuple[str, str], ...]
    subjects: tuple[str, ...]
    factual: bool

    @property
    def roles(self):
        # Inspect the cited wording independently when synthesis rephrased it.
        if self.factual:
            quotes = dict(self.observations)
            if any(len(item.references) == 1 and item.text != quotes[item.references[0]]
                   and any(c.isdigit() for c in item.text) for item in self.assertions):
                return ("analyst", "critic", "researcher")
        return ("analyst", "critic")

    def binding(self, claims, verification, evidence):
        """Recompute after asynchronous work to detect changed inputs, including source provenance."""
        return digest([
            self.roles, self.factual, self.subjects, verification.complete,
            [(item.number, item.text, item.references) for item in self.assertions],
            [(claim.text, claim.evidence_ids) for claim in claims],
            [(check.criterion, check.met, check.evidence_ids) for check in verification.checks],
            [(key, row.get("id"), row.get("step_id"), row.get("url"), row["quote"]) for key, row in evidence.items()],
        ])

    def encode(self, role, findings):
        """One entry per assertion. Only indices into this frozen observation set can persist."""
        numbers = {item.number: item.references for item in self.assertions}
        index = {key: position for position, (key, _) in enumerate(self.observations)}
        if role not in self.roles or type(findings) is not list or len(findings) > len(numbers):
            raise ValueError("Invalid specialist response")
        checked = {}
        for issue in findings:
            if (type(issue) is not Finding or issue.role != role or issue.problem != PROBLEMS[role]
                    or type(issue.claim) is not int or issue.claim not in numbers or issue.claim in checked
                    or type(issue.evidence) is not tuple or not 1 <= len(issue.evidence) <= 20
                    or any(type(ref) is not str or ref not in index for ref in issue.evidence)
                    or len(set(issue.evidence)) != len(issue.evidence)
                    or (role == "analyst" and issue.evidence != numbers[issue.claim])):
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
