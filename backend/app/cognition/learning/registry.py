"""Native SQLAlchemy learning registry. Internal services only; no public write API."""
import time
from hashlib import sha256
from dataclasses import asdict

from sqlalchemy import (
    JSON, Column, Float, ForeignKey, String, Table, UniqueConstraint, select,
    delete,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ...db import Base
from .gym import Case, DatasetManifest, validate_partitions

datasets = Table(
    "learning_datasets", Base.metadata,
    Column("owner", String(64), primary_key=True),
    Column("dataset_id", String(256), primary_key=True),
    Column("version", String(256), primary_key=True),
    Column("checksum", String(64), nullable=False),
    Column("manifest", JSON, nullable=False),
    Column("created_at", Float, nullable=False),
)
consent = Table(
    "learning_consent", Base.metadata,
    Column("owner", String(64), primary_key=True),
    Column("granted_at", Float, nullable=False),
)
observations = Table(
    "learning_observations", Base.metadata,
    Column("owner", String(64), primary_key=True),
    Column("job_id", String(36), ForeignKey("automation_jobs.id", ondelete="CASCADE"), primary_key=True),
    Column("metrics", JSON, nullable=False),
    Column("created_at", Float, nullable=False),
)
records = Table(
    "learning_review_records", Base.metadata,
    Column("owner", String(64), primary_key=True),
    Column("kind", String(24), primary_key=True),
    Column("record_id", String(64), primary_key=True),
    Column("payload", JSON, nullable=False),
    Column("created_at", Float, nullable=False),
    UniqueConstraint("owner", "kind", "record_id"),
)
TABLES = (datasets, consent, observations, records)


def _lock(session, owner=None):
    # Serialize publication across owners; avoid cross-workspace split leakage.
    if session.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Learning registry requires PostgreSQL")
    from sqlalchemy import text
    session.execute(text("SET LOCAL lock_timeout = '1000ms'"))
    session.execute(text("SET LOCAL statement_timeout = '3000ms'"))
    key = 73278119 if owner is None else int.from_bytes(
        sha256(owner.encode()).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def _decode(raw):
    return DatasetManifest(**{**raw, "cases": tuple(Case(**case) for case in raw["cases"])})


def publish_dataset(session, owner, manifest):
    """Called only by authorized dataset publishers after independent artifact checks."""
    _lock(session)
    rows = session.execute(select(datasets.c.owner, datasets.c.manifest).limit(501)).all()
    if len(rows) > 500:
        raise RuntimeError("Registry capacity reached; indexed partition registry required")
    # Names are workspace-local, but fixture provenance may not cross partitions.
    existing = tuple(_decode({**row.manifest,
                              "dataset_id": sha256((row.owner + "\0" + row.manifest["dataset_id"]).encode()).hexdigest()})
                     for row in rows)
    scoped = _decode({**asdict(manifest), "dataset_id": sha256((owner + "\0" + manifest.dataset_id).encode()).hexdigest()})
    validate_partitions((*existing, scoped))
    previous = session.execute(select(datasets.c.checksum).where(
        datasets.c.owner == owner, datasets.c.dataset_id == manifest.dataset_id,
        datasets.c.version == manifest.version)).scalar_one_or_none()
    if previous is not None:
        if previous != manifest.checksum:
            raise ValueError("Published dataset is immutable")
        return previous
    session.execute(datasets.insert().values(owner=owner, dataset_id=manifest.dataset_id,
                    version=manifest.version, checksum=manifest.checksum,
                    manifest=asdict(manifest), created_at=time.time()))
    return manifest.checksum


def get_dataset(session, owner, dataset_id, version, *, evaluator=False):
    row = session.execute(select(datasets).where(
        datasets.c.owner == owner, datasets.c.dataset_id == dataset_id,
        datasets.c.version == version)).mappings().one_or_none()
    if row is None:
        raise LookupError("Dataset not found")
    manifest = _decode(row["manifest"])
    if manifest.checksum != row["checksum"]:
        raise ValueError("Manifest integrity failure")
    if manifest.partition in {"held-out", "adversarial"} and not evaluator:
        raise PermissionError("Restricted evaluation partition")
    return manifest


def set_participation(session, owner, enabled):
    _lock(session, owner)
    if type(enabled) is not bool:
        raise ValueError("Explicit consent required")
    if enabled:
        session.execute(pg_insert(consent).values(owner=owner, granted_at=time.time())
                        .on_conflict_do_nothing())
    else:
        session.execute(delete(consent).where(consent.c.owner == owner))
        session.execute(delete(observations).where(observations.c.owner == owner))
        session.execute(delete(records).where(records.c.owner == owner,
                        records.c.kind.in_(("feedback", "candidate"))))


def _append_record(session, owner, kind, record_id, payload):
    """Internal immutable persistence; callers must enforce review permissions and schema."""
    if kind not in {"feedback", "prompt", "model", "evaluation", "candidate"}:
        raise ValueError("Unknown record type")
    session.execute(records.insert().values(owner=owner, kind=kind, record_id=record_id,
                    payload=payload, created_at=time.time()))
