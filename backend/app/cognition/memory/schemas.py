"""Validated memory data, never instructions or authorization."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Strict):
    type: Literal["user", "observation", "research", "inference"]
    reference: str = Field(min_length=1, max_length=2048)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


def episode_bound(provenance, job_id):
    """Older native episodes can omit the empty evidence list."""
    source = {"type": "observation", "reference": f"task:{job_id}"}
    return provenance == [source] or provenance == [{**source, "evidence_ids": []}]


class Candidate(Strict):
    category: Literal["working", "episodic", "semantic", "procedural", "user", "workspace"]
    kind: Literal["user", "observation", "research", "inference"]
    content: str = Field(min_length=10, max_length=4000)
    provenance: list[Source] = Field(min_length=1, max_length=20)
    namespace: str = Field(default="workspace", min_length=1, max_length=36)
    access: Literal["workspace", "task", "private"] = "workspace"
    agent_id: str = Field(default="", max_length=80)
    task_id: str | None = Field(default=None, max_length=36)
    source_job_id: str | None = Field(default=None, max_length=36)
    conversation_id: str | None = Field(default=None, max_length=36)
    subject: str = Field(default="", max_length=200)
    predicate: str = Field(default="", max_length=80)
    object: str = Field(default="", max_length=400)
    properties: dict[str, str] = Field(default_factory=dict, max_length=12)
    confidence: float = Field(default=.5, ge=0, le=1)
    importance: float = Field(default=.5, ge=0, le=1)
    valid_from: float | None = Field(default=None, ge=0)
    valid_until: float | None = Field(default=None, ge=0)
    ttl_days: int | None = Field(default=None, ge=1, le=3650)

    @model_validator(mode="after")
    def consistent(self):
        if self.valid_until is not None and self.valid_from is not None and self.valid_until <= self.valid_from:
            raise ValueError("Validity interval must be nonempty")
        if self.access == "task" and not self.task_id:
            raise ValueError("Task sharing requires a task")
        if self.access == "private" and not self.agent_id:
            raise ValueError("Private memory requires an agent")
        if any((self.subject, self.predicate, self.object)) and not all((self.subject, self.predicate, self.object)):
            raise ValueError("Graph facts require subject, predicate and object")
        if self.category in {"user", "workspace"} and self.kind != "user":
            raise ValueError("Preferences and configuration require explicit user input")
        return self


class NativeEpisode(Candidate):
    """Internal worker counters. The public Candidate contract keeps its 12-key cap."""
    category: Literal["episodic"] = "episodic"
    kind: Literal["observation"] = "observation"
    source_job_id: str = Field(min_length=1, max_length=36)
    properties: dict[str, str] = Field(default_factory=dict, max_length=24)


class Search(Strict):
    query: str = Field(min_length=1, max_length=2000)
    namespace: str = Field(default="workspace", min_length=1, max_length=36)
    category: str | None = Field(default=None, max_length=16)
    limit: int = Field(default=10, ge=1, le=50)
    at: float | None = Field(default=None, ge=0)
    known_at: float | None = Field(default=None, ge=0)
    task_id: str | None = Field(default=None, max_length=36)
    agent_id: str = Field(default="", max_length=80)


class Correction(Strict):
    revision: int = Field(ge=1)
    content: str = Field(min_length=10, max_length=4000)
    reason: str = Field(min_length=3, max_length=240)
    object: str | None = Field(default=None, min_length=1, max_length=400)


class Retention(Strict):
    revision: int = Field(ge=1)
    enabled: bool
    retention_days: int = Field(ge=1, le=3650)


class BulkDelete(Strict):
    ids: list[str] = Field(min_length=1, max_length=200)


class Batch(Strict):
    items: list[Candidate] = Field(min_length=1, max_length=200)


class Feedback(Strict):
    revision: int = Field(ge=1, strict=True)
    helpful: bool | None = Field(strict=True)
