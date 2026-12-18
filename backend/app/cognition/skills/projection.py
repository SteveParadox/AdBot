"""One bounded declarative skill. No network, DOM, file or model access."""
from collections import Counter
import json
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field

from .contracts import SkillOperation

ENGINE = "capture-matrix-v1"
OPERATIONS = (SkillOperation.EXTRACT_FIELDS, SkillOperation.VERIFY_CITATIONS,
              SkillOperation.NORMALIZE_RECORDS, SkillOperation.DEDUPLICATE, SkillOperation.COMPOSE_REPORT)
MAX_ROWS, MAX_COLUMNS, MAX_BYTES, MAX_REFERENCES = 100, 12, 64000, 32


def comparison_key(value):
    """Conservative collision signal only. Preserve original cells and identifiers."""
    return " ".join(normalize("NFKC", value).casefold().split())


class ProjectionRow(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    values: list[str]
    evidence_ids: list[str]
    record_indices: list[int]


class Report(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    columns: list[str] = Field(min_length=1, max_length=MAX_COLUMNS)
    source_rows: int = Field(ge=1, le=MAX_ROWS)
    distinct_rows: int = Field(ge=1, le=MAX_ROWS)
    rows: list[ProjectionRow] = Field(min_length=1, max_length=MAX_ROWS)


def field_names(result):
    records = result.get("structured_records")
    if not isinstance(records, list) or not 1 <= len(records) <= MAX_ROWS:
        raise ValueError("Outside projection row budget")
    values = records[0].get("fields") if isinstance(records[0], dict) else None
    if not isinstance(values, dict) or not 1 <= len(values) <= MAX_COLUMNS:
        raise ValueError("Unsupported column count")
    if (any(not isinstance(name, str) or not name.strip() or len(name) > 64
            or not name.isprintable() for name in values)
            or len({comparison_key(name) for name in values}) != len(values)):
        raise ValueError("Unsupported field names")
    return tuple(sorted(values))


def _citations(result):
    verification = result.get("verification")
    if (result.get("partial") or result.get("quality") == "partial" or not isinstance(verification, dict)
            or verification.get("complete") is not True or verification.get("historical_unverified")):
        raise ValueError("Projection requires a completed verified result")
    checks = verification.get("checks")
    evidence = result.get("evidence")
    if (not isinstance(checks, list) or not 1 <= len(checks) <= 60
            or not isinstance(evidence, list) or not 1 <= len(evidence) <= 256):
        raise ValueError("Invalid verification context")
    citations = {}
    for item in evidence:
        key = item.get("id") if isinstance(item, dict) else None
        if not isinstance(key, str) or not key or key in citations:
            raise ValueError("Ambiguous evidence reference")
        citations[key] = item
    supported = set()
    for check in checks:
        ids = check.get("evidence_ids") if isinstance(check, dict) else None
        if (not isinstance(ids, list) or not 1 <= len(ids) <= len(evidence)
                or check.get("met") is not True or any(not isinstance(i, str) or i not in citations for i in ids)):
            raise ValueError("Missing supporting observation")
        supported.update(ids)
    return {key: citations[key] for key in supported}


def project(result: dict, fields: tuple[str, ...]) -> Report:
    """Group exact field tuples. They are projections, not unique real-world entities.

    Each cell must occur on one quoted capture row. This is an additional
    integrity check on server-mapped fields, not independent proof of truth.
    """
    if field_names(result) != fields:
        raise ValueError("Schema drift")
    citations = _citations(result)
    records = result["structured_records"]
    grouped, lines = {}, {}
    size = 0
    for index, record in enumerate(records):
        if not isinstance(record, dict) or record.get("classification", "match") != "match":
            raise ValueError("Unverified record")
        step, values = record.get("step_id"), record.get("fields")
        if (type(step) is not int or step <= 0 or not isinstance(values, dict)
                or len(values) != len(fields) or values.keys() != set(fields)):
            raise ValueError("Unbound capture or incompatible fields")
        key = f"capture-{step}"
        item = citations.get(key, {})
        url = record.get("source_url")
        if (not isinstance(url, str) or not url or item.get("url") != url or item.get("step_id") != step
                or item.get("verification_status") != "verified"):
            raise ValueError("Source binding mismatch")
        if key not in lines:
            quote = item.get("quote")
            if (not isinstance(quote, str) or not quote or len(quote) > 4000 or len(lines) >= MAX_REFERENCES):
                raise ValueError("Invalid citation size")
            size += len(quote.encode())
            lines[key] = [Counter(line.split(" | ")) for line in quote.splitlines()]
        cells = tuple(values[name] for name in fields)
        if any(not isinstance(v, str) or not v.strip() or len(v) > 1000 for v in cells):
            raise ValueError("Invalid capture value")
        size += sum(len(value.encode()) for value in cells)
        if size > MAX_BYTES:
            raise ValueError("Projection exceeds byte budget")
        required = Counter(cells)
        if not any(required <= line for line in lines[key]):
            raise ValueError("Captured values do not share a supporting row")
        row = grouped.setdefault(cells, ProjectionRow(values=list(cells), evidence_ids=[], record_indices=[]))
        row.record_indices.append(index)
        if key not in row.evidence_ids:
            row.evidence_ids.append(key)
    report = Report(columns=list(fields), source_rows=len(records), distinct_rows=len(grouped), rows=list(grouped.values()))
    if len(json.dumps(report.model_dump()).encode()) > MAX_BYTES:
        raise ValueError("Projection output exceeds budget")
    return report
