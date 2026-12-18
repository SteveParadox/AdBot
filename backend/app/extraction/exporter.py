import asyncio
import csv
import hashlib
import io
import json
import time
import threading

from sqlalchemy import select

from ..config import settings
from ..db import Dataset, DatasetExport, ExtractedRecord, RecordRevision, Job, transaction, uid
from ..jobs import admission_deadline, owned_job
from ..concurrency import IOExecutor


def csv_value(value):
    text = (
        ""
        if value is None
        else json.dumps(value, ensure_ascii=False)
        if isinstance(value, (dict, list))
        else str(value)
    )
    if text.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        text = "'" + text
    return text


def flatten(value, prefix=""):
    result = {}
    for key, item in value.items():
        name = prefix + "." + key if prefix else key
        if isinstance(item, dict):
            result.update(flatten(item, name))
        else:
            result[name] = item
    return result


def intact(artifact, *, allow_legacy=False):
    """Recheck the published bytes against the receipt of the fenced writer."""
    checksum = artifact.options.get("content_sha256")
    if not checksum:
        return allow_legacy
    if not artifact.filename:
        return False
    root = settings().artifact_dir / "exports"
    path = root / artifact.filename
    try:
        if (path.is_symlink() or path.resolve().parent != root.resolve() or not path.is_file()
                or path.stat().st_size != artifact.bytes or artifact.bytes > settings().extraction_max_export_bytes):
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == checksum
    except OSError:
        return False


def _request(job, artifact, dataset):
    """A staged export cannot acquire a new audience or selection on retry."""
    from ..agent.review_protocol import digest
    return digest({
        "version": 1, "job": job.id, "owner": job.owner, "site": job.website_id, "kind": job.job_type,
        "dataset": dataset.id, "version_id": dataset.version, "schema_id": dataset.schema_id, "active": dataset.active,
        "definition": job.snapshot.get("export_schema") if job.job_type == "export" else job.snapshot.get("extraction"),
        "partial_scope": job.snapshot.get("partial_record_scope"),
        "format": artifact.format, "options": {k: v for k, v in artifact.options.items() if k != "content_sha256"},
    })


def _receipt(request, artifact):
    from ..agent.review_protocol import digest
    return digest({
        "request": request, "filename": artifact.filename, "hash": artifact.options.get("content_sha256"),
        "rows": artifact.rows, "bytes": artifact.bytes, "expires": artifact.expires_at,
    })


def published(session, job):
    """A lost worker acknowledgement is safe to recover only from these same bytes."""
    receipt = job.execution_state.get("export_receipt")
    artifact = session.get(DatasetExport, job.id, with_for_update=True)
    if (not receipt or not artifact or not artifact.filename
            or artifact.filename != job.execution_state.get("export_filename")):
        return False
    dataset = session.get(Dataset, artifact.dataset_id, with_for_update={"read": True})
    if not dataset or dataset.owner != job.owner or dataset.website_id != job.website_id:
        return False
    request = _request(job, artifact, dataset)
    return (request == job.execution_state.get("export_request") and receipt == _receipt(request, artifact)
            and intact(artifact) and artifact.expires_at > time.time())


def _admit(session, job):
    lease = admission_deadline(session, job)
    deadline = job.started_at + job.snapshot["configuration"]["max_duration_seconds"]
    if job.cancel_requested:
        raise InterruptedError("Export cancelled")
    if deadline <= time.time():
        raise TimeoutError("Session duration limit exceeded")
    return lease, deadline


def export(job_id, token, stop=None):
    root = settings().artifact_dir / "exports"
    root.mkdir(parents=True, exist_ok=True)
    with transaction() as session:
        job = owned_job(session, job_id, token, write=True)
        _admit(session, job)
        artifact = session.get(DatasetExport, job_id)
        dataset = session.get(Dataset, artifact.dataset_id)
        if not dataset or dataset.owner != job.owner or dataset.website_id != job.website_id:
            raise ValueError("Dataset unavailable")
        version = dataset.version
        dataset_id, kind, options = dataset.id, artifact.format, artifact.options
        if job.job_type == "agent":
            # The original extraction contract already froze this schema.
            # Generating a file must not mutate the worker's authority snapshot.
            source = job.snapshot["extraction"]
            if (source["dataset_id"] != dataset_id or source["schema_id"] != dataset.schema_id
                    or dataset.website_id != job.website_id or not dataset.active
                    or not options.get("source_record_hashes")
                    or options["source_record_hashes"] != job.execution_state.get("agent_record_scope")):
                raise ValueError("Agent export no longer matches its authorized dataset scope")
            definition = source["definition"]
        else:
            definition = job.snapshot["export_schema"]
        if artifact.filename or "export_receipt" in job.execution_state:
            if not published(session, job):
                raise ValueError("Prior export no longer matches its verified receipt")
            _admit(session, job)
            return
        columns = options["columns"] or list(definition["fields"])
        batch_size = 1 if options["include_revisions"] else 100
        selected_ids = None
        selected_hashes = None
        partial = options.get("partial")
        scope = options.get("source_record_hashes")
        if partial:
            if dataset.schema_id != partial["schema_id"]:
                raise ValueError("Dataset schema changed before partial export")
            scope = job.snapshot.get("partial_record_scope")
            if not scope:
                raise ValueError("Missing partial record scope")
        if options.get("query") is not None or partial:
            from .query import DatasetQuery, select_records
            selection = DatasetQuery.model_validate(options.get("query") or {})
            selected = select_records(session, dataset.id, definition, selection, scope)
            if partial and not selected:
                raise ValueError("No valid task records match the original selection")
            selected_ids = [row.id for row in selected]
            selected_hashes = {row.id: row.content_hash for row in selected}
            if not partial:
                artifact.options = {**options, "selected_record_hashes": selected_hashes, "selected_record_ids": selected_ids}
        request = _request(job, artifact, dataset)
        if job.execution_state.get("export_request", request) != request:
            raise ValueError("Interrupted export no longer matches its original selection")
        filename = uid() + "." + kind
        _admit(session, job)
        job.execution_state = {**job.execution_state, "export_filename": filename, "export_request": request}

    path = root / filename
    written = rows = 0
    checksum = hashlib.sha256()

    def write(file, text):
        nonlocal written
        encoded = text.encode("utf-8")
        written += len(encoded)
        if written > settings().extraction_max_export_bytes:
            raise ValueError("Export exceeds operator size limit; select fewer columns or records")
        file.write(encoded)
        checksum.update(encoded)

    try:
        with path.open("xb") as file:
            if kind == "json":
                header = {"schema": definition, "dataset_version": version}
                if partial:
                    header["partial"] = partial
                if options.get("query") is not None:
                    header["query"] = options["query"]
                write(file, json.dumps(header, ensure_ascii=False)[:-1] + ',"records":[')
            else:
                buffer = io.StringIO(newline="")
                metadata_columns = ["__adbot_partial", "__adbot_provenance"] if partial else []
                csv.writer(buffer).writerow([*columns, *metadata_columns])
                write(file, buffer.getvalue())
            cursor = ""
            selected_offset = 0
            while True:
                if stop is not None and stop.is_set():
                    raise InterruptedError("Export worker stopped")
                with transaction() as session:
                    job = owned_job(session, job_id, token)
                    _admit(session, job)
                    from ..automation import get_policy

                    paused = job.pause_requested or get_policy(session).paused
                    if paused:
                        batch = None
                    else:
                        if selected_ids is not None:
                            ids = selected_ids[selected_offset:selected_offset + batch_size]
                            found = {r.id: r for r in session.scalars(select(ExtractedRecord).where(ExtractedRecord.dataset_id == dataset_id, ExtractedRecord.id.in_(ids)))}
                            if len(found) != len(ids) or any(found[i].content_hash != selected_hashes[i] for i in ids):
                                raise ValueError("Query records changed during export")
                            batch = [found[i] for i in ids]
                        else:
                            query = select(ExtractedRecord).where(
                                ExtractedRecord.dataset_id == dataset_id, ExtractedRecord.id > cursor
                            )
                            batch = session.scalars(query.order_by(ExtractedRecord.id).limit(batch_size)).all()

                    if session.get(Dataset, dataset_id).version != version:
                        raise ValueError("Dataset changed during export; retry to obtain a consistent version")
                    values = []
                    for row in batch or []:
                        if scope is not None:
                            if row.id not in scope:
                                continue
                            if row.content_hash != scope[row.id] or row.status != "active":
                                raise ValueError("Task records changed during export; re-observe before exporting")
                        value = {
                            "id": row.id,
                            "data": row.data,
                            "provenance": row.provenance,
                            "status": row.status,
                            "validation_status": row.validation_status,
                            "first_seen": row.first_seen,
                            "last_seen": row.last_seen,
                        }
                        if options["include_revisions"]:
                            value["revisions"] = [
                                {"number": r.number, "data": r.data, "provenance": r.provenance}
                                for r in session.scalars(
                                    select(RecordRevision)
                                    .where(RecordRevision.record_id == row.id)
                                    .order_by(RecordRevision.number)
                                )
                            ]
                        values.append(value)
                    next_cursor = batch[-1].id if batch else None
                if paused:
                    if stop is None:
                        raise InterruptedError("Export is paused")
                    stop.wait(0.25)
                    continue
                if not batch:
                    break
                for value in values:
                    if kind == "json":
                        write(file, ("," if rows else "") + json.dumps(value, ensure_ascii=False, allow_nan=False))
                    else:
                        buffer = io.StringIO(newline="")
                        values_flat = flatten(value["data"])
                        csv.writer(buffer).writerow(
                            [csv_value(values_flat.get(column, value["data"].get(column))) for column in columns]
                            + ([csv_value(partial), csv_value(value["provenance"])] if partial else [])
                        )
                        write(file, buffer.getvalue())
                    rows += 1
                cursor = next_cursor
                selected_offset += len(batch)
                with transaction() as session:
                    job = owned_job(session, job_id, token, write=True)
                    _admit(session, job)
                    if job.execution_state.get("export_filename") != filename:
                        raise InterruptedError("Export writer changed")
                    artifact = session.get(DatasetExport, job_id)
                    artifact.rows, artifact.bytes = rows, written
            if kind == "json":
                write(file, "]}")
        with transaction() as session:
            from ..agent.publication import commit_fence, lock_controls
            from ..automation import get_policy
            lock_controls(session)
            job = owned_job(session, job_id, token, write=True)
            lease, deadline = _admit(session, job)
            policy = get_policy(session)
            if (policy.emergency_stop or job.job_type in policy.disabled or job.website_id in policy.disabled_websites
                    or job.execution_state.get("export_filename") != filename
                    or "export_receipt" in job.execution_state or (stop is not None and stop.is_set())):
                raise InterruptedError("Export cancelled before publication")
            artifact = session.get(DatasetExport, job_id, with_for_update=True)
            dataset = session.get(Dataset, dataset_id, with_for_update={"read": True})
            if (not dataset or dataset.version != version or dataset.owner != job.owner
                    or dataset.website_id != job.website_id or artifact.dataset_id != dataset_id):
                raise ValueError("Dataset changed during export; retry")
            if job.execution_state.get("export_request") != request or request != _request(job, artifact, dataset):
                raise ValueError("Export selection changed before publication")
            if scope is not None and rows != len(selected_ids if selected_ids is not None else scope):
                raise ValueError("Task record scope changed during export")
            artifact.filename, artifact.rows, artifact.bytes = filename, rows, written
            artifact.options = {**artifact.options, "content_sha256": checksum.hexdigest()}
            artifact.expires_at = time.time() + settings().extraction_export_ttl_seconds
            job.execution_state = {**job.execution_state, "export_receipt": _receipt(request, artifact)}
            commit_fence(session, lease, deadline)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


class ExportRunner:
    def __init__(self, job_id, token):
        self.id, self.token = job_id, token
        with transaction() as session:
            self.cfg = owned_job(session, job_id, token).snapshot["configuration"]
        self.gate = asyncio.Event()
        self.gate.set()

    async def run(self):
        # A bounded dedicated operation; no browser/page objects cross threads.
        async with IOExecutor(1) as executor:
            stop = threading.Event()
            try:
                await executor.run(export, self.id, self.token, stop)
            finally:
                stop.set()


def cleanup(session):
    from sqlalchemy import delete
    from ..db import Dataset, DataChange, ExtractionIssue

    now = time.time()
    for row in session.scalars(
        select(DatasetExport)
        .join(Job, Job.id == DatasetExport.job_id)
        .where(DatasetExport.expires_at < now, Job.status.in_(["completed", "failed", "cancelled"]))
    ):
        if row.filename:
            (settings().artifact_dir / "exports" / row.filename).unlink(missing_ok=True)
            row.filename = None
    active_files = {
        job.execution_state.get("export_filename")
        for job in session.scalars(
            select(Job).where(Job.status.not_in(["completed", "failed", "cancelled"]))
        )
    }
    root = settings().artifact_dir / "exports"
    if root.exists():
        for path in root.iterdir():
            if path.is_file() and path.suffix in {".json", ".csv"} and path.name not in active_files:
                try:
                    if path.stat().st_mtime < now - settings().extraction_export_ttl_seconds:
                        path.unlink(missing_ok=True)
                except (FileNotFoundError, PermissionError):
                    pass
    for dataset in session.scalars(select(Dataset)):
        cutoff = now - dataset.options["retention_days"] * 86400
        deleted = session.execute(
            delete(ExtractedRecord).where(ExtractedRecord.dataset_id == dataset.id, ExtractedRecord.last_seen < cutoff)
        )
        if deleted.rowcount:
            from sqlalchemy import update

            session.execute(update(Dataset).where(Dataset.id == dataset.id).values(version=Dataset.version + 1))
        session.execute(delete(DataChange).where(DataChange.dataset_id == dataset.id, DataChange.created_at < cutoff))
    session.execute(delete(ExtractionIssue).where(ExtractionIssue.created_at < now - settings().retention_days * 86400))
