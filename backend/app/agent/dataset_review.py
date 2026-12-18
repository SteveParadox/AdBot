"""Re-read the job's extraction scope at verification and under the publication lock."""
from dataclasses import dataclass
import time

from sqlalchemy import select

from ..db import Dataset, DatasetExport, ExtractedRecord, ExtractionRun
from ..extraction.engine import digest
from ..extraction.exporter import intact
from ..extraction.persistence import capture_digest
from ..public_urls import sensitive_url
from ..security import Policy
from .deliverables import field_gaps


@dataclass(frozen=True)
class DatasetReview:
    count: int
    missing: tuple[str, ...]


def _selection(session, job, scope, output, requested_format, requested_query):
    """A requested export can discharge only the records in its own fenced bytes."""
    if not output and requested_format not in {"csv", "json"}:
        return scope, None
    export = session.get(DatasetExport, job.id)
    if (not output or not export or export.dataset_id != job.snapshot["extraction"]["dataset_id"]
            or output.get("job_id") != job.id or output.get("format") != export.format
            or output.get("download_url") != f"/api/extraction/exports/{job.id}/download"
            or export.format != requested_format or export.options.get("partial")
            or export.options.get("query") != requested_query
            or export.options.get("source_record_hashes") != scope or export.expires_at <= time.time()
            or not intact(export)):
        raise ValueError("The requested artifact has no current task-bound export")
    selected = export.options.get("selected_record_hashes", scope)
    ids = export.options.get("selected_record_ids", list(selected))
    if (not selected or export.rows != len(selected) or len(ids) != len(selected) or set(ids) != set(selected)
            or any(scope.get(key) != value for key, value in selected.items())):
        raise ValueError("The export record selection differs from its captured scope")
    if requested_query is not None:
        from ..extraction.query import DatasetQuery, select_records

        rows = select_records(session, export.dataset_id, job.snapshot["extraction"]["definition"],
                              DatasetQuery.model_validate(requested_query), scope)
        if [row.id for row in rows] != ids:
            raise ValueError("The selected records do not reproduce the task query")
    return selected, export.options.get("columns") if export.format == "csv" else None


def inspect_dataset(session, job, request, *, final=False, output=None, requested_format=None, requested_query=None):
    """Validate the live run, including partial runs before finish() has set a status."""
    snap = job.snapshot["extraction"]
    dataset_id = snap["dataset_id"]
    scope = job.execution_state.get("agent_record_scope", {})
    receipts = job.execution_state.get("agent_record_receipts", {})
    statement = select(Dataset).where(Dataset.id == dataset_id)
    dataset = session.scalar(statement.with_for_update() if final else statement)
    run = session.get(ExtractionRun, job.id)
    if (not run or not dataset or not dataset.active or dataset.owner != job.owner
            or dataset.website_id != job.website_id or run.dataset_id != dataset.id
            or run.schema_id != snap["schema_id"] or dataset.schema_id != run.schema_id
            or not isinstance(scope, dict) or len(scope) > 10000):
        raise ValueError("Capture is not bound to the current task dataset and schema")
    selected, columns = (_selection(session, job, scope, output, requested_format, requested_query)
                         if final else (scope, None))
    definition = snap["definition"]
    ignored = set(definition.get("ignored_change_fields", ()))
    projected = set(columns or definition["fields"])
    missing = set()
    if run.status in {"failed", "cancelled"}:
        missing.add("extraction_failed")
    if request.exhaustive or output:
        if run.truncated or run.invalid_count or run.status == "partial" or scope and not run.pages:
            missing.add("extraction_partial")
        if request.exhaustive and len(selected) != len(scope):
            missing.add("inventory_coverage")
    if final and (not selected or not run.pages or run.valid_count < len(scope)):
        missing.add("dataset_scope")
    if not final and missing:
        raise ValueError("Partial or truncated extraction cannot establish the requested complete inventory")
    policy = Policy(job.snapshot["allowed_domains"], job.snapshot.get("configuration"))
    urls = set()
    ids = list(scope)
    for start in range(0, len(ids), 250):
        block = ids[start:start + 250]
        query = select(ExtractedRecord).where(
            ExtractedRecord.dataset_id == dataset_id, ExtractedRecord.id.in_(block), ExtractedRecord.status == "active",
        )
        rows = session.scalars(query).all()
        if len(rows) != len(block) or any(row.content_hash != scope[row.id] for row in rows):
            raise ValueError("Task records changed in a concurrent run; re-observe before export")
        if not final:
            continue
        for row in rows:
            if row.id not in selected:
                continue
            data = row.data
            if (row.validation_status not in {"valid", "incomplete"}
                    or row.provenance.get("schema_id") != run.schema_id
                    or receipts.get(row.id) != capture_digest(job.id, row.id, run.schema_id,
                                                              row.provenance.get("source_url"), row.identity,
                                                              data, row.validation_status)
                    or row.content_hash != digest({k: v for k, v in data.items() if k not in ignored})):
                raise ValueError("Dataset values changed after the task capture")
            if field_gaps(request, data, projected):
                missing.add("required_fields")
            try:
                url = row.provenance["source_url"]
                if sensitive_url(url):
                    raise ValueError("A private URL cannot establish a source")
                urls.add(policy.check(url))
            except (KeyError, TypeError, ValueError):
                missing.add("source_authorization")
    if final:
        missing.update(request.source_gaps(urls))
    return DatasetReview(len(selected), tuple(sorted(missing)))
