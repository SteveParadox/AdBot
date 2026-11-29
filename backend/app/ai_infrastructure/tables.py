"""Native SQLAlchemy storage; authoritative state never depends on Redis."""
import time
from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint, text as sql_text
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base, uid


class Workspace(Base):
    __tablename__ = 'ai_workspaces'
    owner: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    policy: Mapped[dict] = mapped_column(JSON, default=dict)


class Record(Base):
    __tablename__ = 'ai_records'
    __table_args__ = (UniqueConstraint('owner', 'kind', 'name', 'version'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer)
    value: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Budget(Base):
    __tablename__ = 'ai_budgets'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    scope: Mapped[str] = mapped_column(String(160))
    window: Mapped[int] = mapped_column(Integer)
    used: Mapped[dict] = mapped_column(JSON, default=dict)


class Reservation(Base):
    __tablename__ = 'ai_reservations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    task_id: Mapped[str] = mapped_column(String(36), default='')
    model_id: Mapped[str] = mapped_column(String(120), default='')
    accounts: Mapped[list] = mapped_column(JSON)
    amounts: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default='pending')
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Event(Base):
    __tablename__ = 'ai_events'
    __table_args__ = (Index('ix_ai_events_owner_created', 'owner', 'created_at'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner: Mapped[str] = mapped_column(String(64))
    task_id: Mapped[str] = mapped_column(String(36), default='')
    trace_id: Mapped[str] = mapped_column(String(32), default='')
    kind: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str] = mapped_column(String(120), default='')
    status: Mapped[str] = mapped_column(String(24))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class CacheEntry(Base):
    __tablename__ = 'ai_cache_entries'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    epoch: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    value: Mapped[dict] = mapped_column(JSON)
    stored_at: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float] = mapped_column(Float, index=True)


class Document(Base):
    __tablename__ = 'ai_documents'
    __table_args__ = (UniqueConstraint('owner', 'content_hash'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey('automation_jobs.id', ondelete='CASCADE'), unique=True)
    filename: Mapped[str] = mapped_column(String(160))
    media_type: Mapped[str] = mapped_column(String(80))
    content_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    expires_at: Mapped[float] = mapped_column(Float, index=True)


class Chunk(Base):
    __tablename__ = 'ai_chunks'
    __table_args__ = (UniqueConstraint('document_id', 'ordinal'),
        Index('ix_ai_chunks_fts', sql_text("to_tsvector('simple'::regconfig, text)"),
              postgresql_using='gin').ddl_if(dialect='postgresql'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey('ai_documents.id', ondelete='CASCADE'), index=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
