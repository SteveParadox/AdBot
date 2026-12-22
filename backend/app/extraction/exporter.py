import asyncio
from contextlib import contextmanager
import csv
import hashlib
import io
import json
import os
import stat
import time
import threading

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer

from ..config import settings
from ..db import Dataset, DatasetExport, ExtractedRecord, RecordRevision, Job, Session, transaction, uid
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


def intact(artifact, *, allow_legacy=False, snapshot=None):
    """Recheck the published bytes against the receipt of the fenced writer."""
    if not isinstance(artifact.options, dict):
        return False
    checksum = artifact.options.get("content_sha256")
    if (not checksum and not allow_legacy) or not artifact.filename:
        return False
    root = settings().artifact_dir / "exports"
    path = root / artifact.filename
    try:
        if (artifact.filename != path.name or path.is_symlink()
                or not 0 <= artifact.bytes <= settings().extraction_max_export_bytes):
            return False
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            # Older rows did not always capture a byte count. Stream at most
            # the observed size under the same configured ceiling.
            length = info.st_size if allow_legacy and not checksum and artifact.bytes == 0 else artifact.bytes
            if (not stat.S_ISREG(info.st_mode) or info.st_size != length
                    or length > settings().extraction_max_export_bytes):
                return False
            calculated = hashlib.sha256()
            remaining = length
            while remaining:
                chunk = stream.read(min(remaining, 65536))
                if not chunk:
                    return False
                remaining -= len(chunk)
                calculated.update(chunk)
                if snapshot is not None:
                    snapshot.write(chunk)
            return not stream.read(1) and (not checksum or calculated.hexdigest() == checksum)
    except OSError:
        return False


def _intent(job, artifact):
    """The audience and user selection are fixed before the writer starts."""
    from ..agent.review_protocol import digest
    generated = {"content_sha256", "receipt_version", "selected_record_ids", "selected_record_hashes"}
    return digest({
        "job": job.id, "owner": job.owner, "site": job.website_id, "kind": job.job_type,
        "dataset": artifact.dataset_id, "format": artifact.format,
        "definition": job.snapshot.get("export_schema" if job.job_type == "export" else "extraction"),
        "partial_scope": job.snapshot.get("partial_record_scope"),
        "options": {k: v for k, v in artifact.options.items() if k not in generated},
    })


def bind_intent(job, artifact):
    intent = _intent(job, artifact)
    job.execution_state = {**(job.execution_state or {}), "export_intent": intent}
    if job.job_type == "export":
        job.snapshot = {**job.snapshot, "export_intent": intent}


def _as_submitted(job, artifact):
    state = job.execution_state
    if not all(isinstance(value, dict) for value in (state, job.snapshot, artifact.options)):
        return False
    if "export_intent" not in state and "export_intent" not in job.snapshot:
        # Jobs admitted before submission fingerprints were introduced.
        return True
    intent = _intent(job, artifact)
    return (state.get("export_intent") == intent
            and (job.job_type == "agent" or job.snapshot.get("export_intent") == intent))


def _request(job, artifact, dataset):
    """A staged export cannot acquire a new audience or selection on retry."""
    from ..agent.review_protocol import digest
    return digest({
        "version": 1, "job": job.id, "owner": job.owner, "site": job.website_id, "kind": job.job_type,
        "dataset": dataset.id, "version_id": dataset.version, "schema_id": dataset.schema_id, "active": dataset.active,
        "definition": job.snapshot.get("export_schema") if job.job_type == "export" else job.snapshot.get("extraction"),
        "partial_scope": job.snapshot.get("partial_record_scope"),
        "format": artifact.format,
        "options": {k: v for k, v in artifact.options.items() if k not in {"content_sha256", "receipt_version"}},
    })


def _receipt(request, artifact):
    from ..agent.review_protocol import digest
    return digest({
        "request": request, "job": artifact.job_id, "dataset": artifact.dataset_id, "filename": artifact.filename,
        "format": artifact.format, "options": artifact.options,
        "rows": artifact.rows, "bytes": artifact.bytes, "expires": artifact.expires_at,
    })


def checked_snapshot(job, artifact, *, allow_legacy=False, snapshot=None):
    """Downloads attest the completed snapshot even when new records arrive later."""
    state = job.execution_state
    if not _as_submitted(job, artifact):
        return False
    if (allow_legacy and "receipt_version" not in artifact.options and "export_intent" not in state
            and "export_request" not in state and "export_receipt" not in state):
        return intact(artifact, allow_legacy=True, snapshot=snapshot)
    request = state.get("export_request")
    version = artifact.options.get("receipt_version")
    return bool(request and type(version) is int and version == 1
                and artifact.job_id == job.id and state.get("export_filename") == artifact.filename
                and state.get("export_receipt") == _receipt(request, artifact)
                and intact(artifact, snapshot=snapshot) and artifact.expires_at > time.time())


def published(session, job):
    """Before completion both source identity and committed bytes must still agree."""
    artifact = session.get(DatasetExport, job.id, with_for_update=True)
    if not artifact or not artifact.filename:
        return False
    dataset = session.get(Dataset, artifact.dataset_id, with_for_update={"read": True})
    if not dataset or dataset.owner != job.owner or dataset.website_id != job.website_id:
        return False
    request = _request(job, artifact, dataset)
    return request == job.execution_state.get("export_request") and checked_snapshot(job, artifact)


def _committed(job_id, filename, receipt):
    # A connection can fail after the server commits. Serialize the read
    # behind the writer before deciding whether it is safe to remove bytes.
    # If the outcome cannot be read, leave the file to bounded TTL cleanup.
    with Session() as session:
        job = session.get(Job, job_id, with_for_update=True)
        artifact = session.get(DatasetExport, job_id, with_for_update=True)
        if not artifact or artifact.filename != filename:
            return False
        if (not job or job.execution_state.get("export_receipt") != receipt
                or not checked_snapshot(job, artifact)):
            raise ValueError("Cannot reconcile the stored export")
        return True


def _same_stage(path, created, finished):
    try:
        current = path.lstat()
    except FileNotFoundError:
        return False
    return (stat.S_ISREG(current.st_mode) and current.st_nlink == 1
            and os.path.samestat(created, current)
            and (finished is None or (current.st_size == finished.st_size
                                       and current.st_mtime_ns == finished.st_mtime_ns
                                       and current.st_ctime_ns == finished.st_ctime_ns)))


def _discard_stage(job_id, path, created, finished):
    # Only the error path needs this extra transaction. A competing writer
    # may have claimed this name even if the job lacks a complete receipt.
    try:
        with Session() as session:
            session.scalar(select(Job.id).where(Job.id == job_id).with_for_update())
            named = select(DatasetExport.job_id).where(DatasetExport.filename == path.name)
            if not session.scalar(select(named.exists())) and _same_stage(path, created, finished):
                path.unlink(missing_ok=True)
    except (OSError, SQLAlchemyError):
        # Preserve the original failure. Leave ambiguous files for TTL cleanup.
        pass


def _admit(session, job):
    lease = admission_deadline(session, job)
    deadline = job.started_at + job.snapshot["configuration"]["max_duration_seconds"]
    if job.cancel_requested:
        raise InterruptedError("Export cancelled")
    if deadline <= time.time():
        raise TimeoutError("Session duration limit exceeded")
    return lease, deadline


def _export_rows(dataset_id):
    """Project only the output and scope checks, omitting the raw source copy."""
    return select(
        ExtractedRecord.id, ExtractedRecord.data, ExtractedRecord.provenance,
        ExtractedRecord.status, ExtractedRecord.validation_status, ExtractedRecord.first_seen,
        ExtractedRecord.last_seen, ExtractedRecord.content_hash,
    ).where(ExtractedRecord.dataset_id == dataset_id)


def _wait_for_resume(stop):
    if stop is None:
        raise InterruptedError("Export is paused")
    stop.wait(0.25)


@contextmanager
def _publication_window(job_id, token, filename, stop):
    """Wait outside locks and repeat all authority checks after each pause."""
    from ..agent.publication import lock_controls
    from ..automation import get_policy

    while True:
        with transaction() as session:
            lock_controls(session)
            job = owned_job(session, job_id, token, write=True)
            lease, deadline = _admit(session, job)
            policy = get_policy(session)
            if (policy.emergency_stop or job.job_type in policy.disabled or job.website_id in policy.disabled_websites
                    or job.execution_state.get("export_filename") != filename
                    or "export_receipt" in job.execution_state or (stop is not None and stop.is_set())):
                raise InterruptedError("Export cancelled before publication")
            if not job.pause_requested and not policy.paused:
                yield session, job, lease, deadline
                return
        _wait_for_resume(stop)


def export(job_id, token, stop=None):
    root = settings().artifact_dir / "exports"
    root.mkdir(parents=True, exist_ok=True)
    with transaction() as session:
        job = owned_job(session, job_id, token, write=True)
        _admit(session, job)
        artifact = session.get(DatasetExport, job_id, with_for_update=True)
        if not artifact or not _as_submitted(job, artifact):
            raise ValueError("Export no longer matches the submitted selection")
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
        # A missing older file can still have a live database receipt. Bind
        # each attempt to its job without putting a job ID in the pathname.
        name = hashlib.sha256(f"{job.id}\0{uid()}".encode()).hexdigest()
        filename = name + "." + kind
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

    created = finished = pending = None
    try:
        with path.open("xb") as file:
            created = os.fstat(file.fileno())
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
                    elif selected_ids is not None:
                        ids = selected_ids[selected_offset:selected_offset + batch_size]
                        query = _export_rows(dataset_id).where(ExtractedRecord.id.in_(ids))
                        found = {r.id: r for r in session.execute(query)} if ids else {}
                        if len(found) != len(ids) or any(found[i].content_hash != selected_hashes[i] for i in ids):
                            raise ValueError("Query records changed during export")
                        batch = [found[i] for i in ids]
                        complete = selected_offset + len(batch) == len(selected_ids)
                    else:
                        # Test exhaustion on scanned keys, before scope filtering.
                        # Discard the lookahead in this transaction. The next page
                        # must admit the job and read it again before use.
                        query = _export_rows(dataset_id).where(ExtractedRecord.id > cursor)
                        batch = list(session.execute(query.order_by(ExtractedRecord.id).limit(batch_size + 1)))
                        complete = len(batch) <= batch_size
                        if not complete:
                            batch.pop()
                    if session.scalar(select(Dataset.version).where(Dataset.id == dataset_id)) != version:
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
                    _wait_for_resume(stop)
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
                    # The options may hold the hashes for an entire query.
                    # Check them in full at selection and publication only.
                    artifact = session.get(DatasetExport, job_id, options=(defer(DatasetExport.options),))
                    if not artifact or artifact.dataset_id != dataset_id or artifact.filename:
                        raise InterruptedError("Export target changed")
                    artifact.rows, artifact.bytes = rows, written
                if complete:
                    if stop is not None and stop.is_set():
                        raise InterruptedError("Export worker stopped")
                    break
            if kind == "json":
                write(file, "]}")
            file.flush()
            finished = os.fstat(file.fileno())
        with _publication_window(job_id, token, filename, stop) as (session, job, lease, deadline):
            from ..agent.publication import DeadlineExpired, commit_fence
            artifact = session.get(DatasetExport, job_id, with_for_update=True)
            # A missing row or an existing file without a matched receipt
            # must be reconciled, never replaced by the current writer.
            if not artifact or artifact.filename:
                raise InterruptedError("Export target changed")
            dataset = session.get(Dataset, dataset_id, with_for_update={"read": True})
            if (not dataset or dataset.version != version or dataset.owner != job.owner
                    or dataset.website_id != job.website_id or artifact.dataset_id != dataset_id):
                raise ValueError("Dataset changed during export; retry")
            if (not _as_submitted(job, artifact) or job.execution_state.get("export_request") != request
                    or request != _request(job, artifact, dataset)):
                raise ValueError("Export selection changed before publication")
            if scope is not None and rows != len(selected_ids if selected_ids is not None else scope):
                raise ValueError("Task record scope changed during export")
            if finished.st_size != written or not _same_stage(path, created, finished):
                raise InterruptedError("Export file changed before publication")
            artifact.filename, artifact.rows, artifact.bytes = filename, rows, written
            artifact.options = {**artifact.options, "content_sha256": checksum.hexdigest(), "receipt_version": 1}
            artifact.expires_at = time.time() + settings().extraction_export_ttl_seconds
            job.execution_state = {**job.execution_state, "export_receipt": _receipt(request, artifact)}
            commit_fence(session, lease, deadline)
            # SQL locks cannot fence the filesystem or an independent worker
            # stop. Check both after flushing and before handing off to commit.
            if not _same_stage(path, created, finished):
                raise InterruptedError("Export file changed during publication")
            now = time.time()
            if now >= lease or (stop is not None and stop.is_set()):
                raise InterruptedError("Export cancelled during publication")
            if now >= deadline:
                raise DeadlineExpired
            pending = job.execution_state["export_receipt"]
    except BaseException as exc:
        if pending and _committed(job_id, filename, pending):
            if isinstance(exc, (SQLAlchemyError, ConnectionError, TimeoutError)):
                return
        elif created is not None:
            _discard_stage(job_id, path, created, finished)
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
    active_files = {
        job.execution_state.get("export_filename")
        for job in session.scalars(
            select(Job).where(Job.status.not_in(["completed", "failed", "cancelled"]))
        )
    }
    # A committed file can be older than its publication time. Clock drift
    # or copying stored bytes must not shorten the database retention window.
    active_files.update(session.scalars(select(DatasetExport.filename).where(
        DatasetExport.filename.is_not(None), DatasetExport.expires_at >= now,
    )))
    root = settings().artifact_dir / "exports"
    for row in session.scalars(
        select(DatasetExport)
        .join(Job, Job.id == DatasetExport.job_id)
        .where(DatasetExport.expires_at < now, Job.status.in_(["completed", "failed", "cancelled"]))
    ):
        if row.filename:
            # Legacy rows may share a path with another live delivery.
            path = root / row.filename
            if row.filename == path.name and row.filename not in active_files:
                path.unlink(missing_ok=True)
            row.filename = None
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
