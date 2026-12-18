"""Identify review needs in a verified report without changing any source rows.

Compatibility variants are candidate aliases, never an assertion that two
entities are the same. Preserve case, leading zeros and every field value.
"""
from collections import defaultdict
import json

from pydantic import BaseModel, ConfigDict, Field

from .projection import MAX_BYTES, MAX_COLUMNS, MAX_REFERENCES, MAX_ROWS, Report, comparison_key


class IdentityFinding(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    record_indices: list[int] = Field(min_length=2, max_length=MAX_ROWS)
    evidence_ids: list[str] = Field(min_length=1, max_length=MAX_REFERENCES)
    identity_forms: int = Field(ge=1, le=MAX_ROWS)
    conflicting_fields: list[str] = Field(max_length=MAX_COLUMNS-1)


class IdentityReview(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    identity_field: str = Field(min_length=1, max_length=64)
    rows_checked: int = Field(ge=1, le=MAX_ROWS)
    repeated_groups: int = Field(ge=0, le=MAX_ROWS // 2)
    alias_groups: int = Field(ge=0, le=MAX_ROWS // 2)
    conflicting_groups: int = Field(ge=0, le=MAX_ROWS // 2)
    findings: list[IdentityFinding] = Field(max_length=MAX_ROWS // 2)


def audit(report: Report, identity: str) -> IdentityReview:
    """Use the approved key to surface candidate collisions and divergent columns."""
    if (identity not in report.columns or len(set(report.columns)) != len(report.columns)
            or report.distinct_rows != len(report.rows)):
        raise ValueError("Identity review needs the approved schema")
    position = report.columns.index(identity)
    occupied, clusters = set(), defaultdict(list)
    for row in report.rows:
        if (len(row.values) != len(report.columns) or not row.evidence_ids or not row.record_indices
                or len(row.record_indices) > MAX_ROWS or len(row.evidence_ids) > MAX_REFERENCES):
            raise ValueError("Unbound identity row")
        for index in row.record_indices:
            if not 0 <= index < report.source_rows or index in occupied:
                raise ValueError("Invalid source index")
            occupied.add(index)
        key = comparison_key(row.values[position])
        if not key:
            raise ValueError("Missing identity")
        clusters[key].append(row)
    if len(occupied) != report.source_rows:
        raise ValueError("Incomplete report")
    findings = []
    for rows in clusters.values():
        indices = sorted(index for row in rows for index in row.record_indices)
        if len(indices) < 2:
            continue
        findings.append(IdentityFinding(
            record_indices=indices,
            evidence_ids=list(dict.fromkeys(key for row in rows for key in row.evidence_ids)),
            identity_forms=len({row.values[position] for row in rows}),
            conflicting_fields=[label for i, label in enumerate(report.columns)
                                if i != position and len({row.values[i] for row in rows}) > 1],
        ))
    return IdentityReview(
        identity_field=identity, rows_checked=report.source_rows, repeated_groups=len(findings),
        alias_groups=sum(f.identity_forms > 1 for f in findings),
        conflicting_groups=sum(bool(f.conflicting_fields) for f in findings),
        findings=sorted(findings, key=lambda f: f.record_indices[0]),
    )


def attach(report: Report, identity: str) -> dict:
    """Never truncate a report or exceed the existing total output byte limit."""
    result = report.model_dump()
    enriched = {**result, "identity_review": audit(report, identity).model_dump()}
    return enriched if len(json.dumps(enriched).encode()) <= MAX_BYTES else result
