"""Human-reviewed answer-quality improvement records, never production updates."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite

from .gym import _digest, _identifier

FEEDBACK_TYPES = frozenset({"incorrect_answer", "incomplete_answer", "incorrect_citation",
                            "irrelevant_source", "outdated_information", "incorrect_extraction",
                            "correct_answer", "excessive_time", "excessive_tokens"})
OBJECTIVE = FEEDBACK_TYPES - {"excessive_time", "excessive_tokens"}
# Deliberately restricted to presentation and answer-quality work.
AREAS = frozenset({"research_synthesis", "document_summary", "citation_format"})


def _hash(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                            allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class VerifiedFeedback:
    owner: str
    task_id: str
    category: str
    evidence_digest: str
    submitted_by: str
    reviewed_by: str
    accepted: bool

    def __post_init__(self):
        for field in (self.owner, self.task_id, self.submitted_by, self.reviewed_by):
            _identifier(field)
        _digest(self.evidence_digest)
        if (self.category not in FEEDBACK_TYPES or type(self.accepted) is not bool
                or self.submitted_by == self.reviewed_by):
            raise ValueError("Independent review required")

    @property
    def record_id(self):
        # Multiple reviewers cannot inflate the same task/category.
        return _hash([self.owner, self.task_id, self.category])


def identify_opportunities(feedback, *, minimum_tasks=3, limit=20):
    """Count only distinct, independently accepted feedback within one workspace.

    No automatic lessons, prompts, routing changes or policy optimization.
    """
    if (type(minimum_tasks) is not int or minimum_tasks < 3
            or type(limit) is not int or not 1 <= limit <= 100):
        raise ValueError("Invalid bounds")
    if not isinstance(feedback, tuple) or len(feedback) > 10000:
        raise ValueError("Invalid feedback batch")
    if any(not isinstance(row, VerifiedFeedback) for row in feedback):
        raise ValueError("Invalid feedback type")
    if len({row.owner for row in feedback}) > 1:
        raise PermissionError("Cross-workspace feedback")
    decisions = {}
    for row in feedback:
        previous = decisions.setdefault(row.record_id, row.accepted)
        if previous != row.accepted:
            raise ValueError("Conflicting feedback decisions")
    grouped = {}
    for row in feedback:
        if row.accepted and row.category in OBJECTIVE and row.category != "correct_answer":
            grouped.setdefault(row.category, set()).add(row.task_id)
    results = [{"category": category, "affected_tasks": len(tasks),
                "recommendation": "Inspect reviewed answer artifacts and add synthetic regression fixtures."}
               for category, tasks in grouped.items() if len(tasks) >= minimum_tasks]
    return tuple(sorted(results, key=lambda x: (-x["affected_tasks"], x["category"]))[:limit])


@dataclass(frozen=True)
class PromptVersion:
    prompt_id: str
    parent_digest: str
    area: str
    text: str
    author: str

    def __post_init__(self):
        _identifier(self.prompt_id)
        _identifier(self.author)
        _digest(self.parent_digest)
        if self.area not in AREAS or type(self.text) is not str or not 1 <= len(self.text) <= 8000:
            raise ValueError("Only reviewed answer-quality prompt drafts are supported")

    @property
    def digest(self):
        return _hash(asdict(self))


@dataclass(frozen=True)
class ModelReview:
    model_id: str
    revision: str
    provider: str
    artifact_digest: str
    report_digest: str
    reviewer: str

    def __post_init__(self):
        for field in (self.model_id, self.revision, self.provider, self.reviewer):
            _identifier(field)
        _digest(self.artifact_digest)
        _digest(self.report_digest)


@dataclass(frozen=True)
class CandidateDraft:
    prompt_digest: str
    feedback_digest: str
    dataset_checksum: str
    proposer: str

    def __post_init__(self):
        for value in (self.prompt_digest, self.feedback_digest, self.dataset_checksum):
            _digest(value)
        _identifier(self.proposer)

    @property
    def digest(self):
        return _hash(asdict(self))


def compare_history(rows):
    """Summarize bounded observations from one configuration/suite cohort."""
    if not isinstance(rows, tuple) or not 1 <= len(rows) <= 10000:
        raise ValueError("Invalid history")
    required = {"dataset_checksum", "config_digest", "passed", "tokens", "latency_ms"}
    for row in rows:
        if type(row) is not dict or not required.issubset(row):
            raise ValueError("Invalid historical observation")
        _digest(row["dataset_checksum"])
        _digest(row["config_digest"])
    if len({(row["dataset_checksum"], row["config_digest"]) for row in rows}) != 1:
        raise ValueError("Incompatible historical cohorts")
    for row in rows:
        if type(row["passed"]) is not bool:
            raise ValueError("Invalid result")
        for k in ("tokens", "latency_ms"):
            if type(row[k]) not in (int, float) or not isfinite(row[k]) or row[k] < 0:
                raise ValueError("Invalid resource metric")
    latency = sorted(row["latency_ms"] for row in rows)
    return {"count": len(rows), "success_rate": sum(row["passed"] for row in rows) / len(rows),
            "average_tokens": sum(row["tokens"] for row in rows) / len(rows),
            "p95_latency_ms": latency[(95 * len(rows) + 99) // 100 - 1]}
