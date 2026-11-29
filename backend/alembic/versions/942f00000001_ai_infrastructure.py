"""Opt-in native AI infrastructure, cache and document jobs."""
from alembic import op
import sqlalchemy as sa

revision = "942f00000001"
down_revision = "731d00000001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("automation_jobs") as batch:
        batch.drop_constraint("ck_job_website_scope", type_="check")
        batch.create_check_constraint("ck_job_website_scope", "(job_type IN ('research', 'document') AND website_id IS NULL) OR (job_type NOT IN ('research', 'document') AND website_id IS NOT NULL)")
    op.create_table("ai_workspaces",
        sa.Column("owner", sa.String(64), primary_key=True, nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
    )
    op.create_table("ai_budgets",
        sa.Column("key", sa.String(64), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(160), nullable=False),
        sa.Column("window", sa.Integer(), nullable=False),
        sa.Column("used", sa.JSON(), nullable=False),
    )
    op.create_index("ix_ai_budgets_owner", "ai_budgets", ["owner"])
    op.create_table("ai_cache_entries",
        sa.Column("key", sa.String(64), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("epoch", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("stored_at", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_ai_cache_entries_owner", "ai_cache_entries", ["owner"])
    op.create_index("ix_ai_cache_entries_expires_at", "ai_cache_entries", ["expires_at"])
    op.create_table("ai_events",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("trace_id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_ai_events_owner_created", "ai_events", ["owner","created_at"])
    op.create_table("ai_records",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("owner", "kind", "name", "version"),
    )
    op.create_index("ix_ai_records_owner", "ai_records", ["owner"])
    op.create_table("ai_reservations",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("accounts", sa.JSON(), nullable=False),
        sa.Column("amounts", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_ai_reservations_owner", "ai_reservations", ["owner"])
    op.create_table("ai_documents",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("automation_jobs.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("filename", sa.String(160), nullable=False),
        sa.Column("media_type", sa.String(80), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("owner", "content_hash"),
    )
    op.create_index("ix_ai_documents_owner", "ai_documents", ["owner"])
    op.create_index("ix_ai_documents_expires_at", "ai_documents", ["expires_at"])
    op.create_table("ai_chunks",
        sa.Column("id", sa.String(36), primary_key=True, nullable=False),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("ai_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.UniqueConstraint("document_id", "ordinal"),
    )
    op.create_index("ix_ai_chunks_document_id", "ai_chunks", ["document_id"])
    op.create_index("ix_ai_chunks_owner", "ai_chunks", ["owner"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE INDEX ix_ai_chunks_fts ON ai_chunks USING gin (to_tsvector('simple', text))")


def downgrade():
    connection = op.get_bind()
    for name in ("ai_documents", "ai_records", "ai_budgets", "ai_reservations"):
        if connection.scalar(sa.text("SELECT count(*) FROM " + name)):
            raise RuntimeError("Back up and explicitly remove AI infrastructure state before downgrade")
    if connection.scalar(sa.text("SELECT count(*) FROM automation_jobs WHERE job_type = 'document'")):
        raise RuntimeError("Drain and remove document jobs before downgrade")
    op.drop_table("ai_chunks")
    op.drop_table("ai_documents")
    op.drop_table("ai_reservations")
    op.drop_table("ai_records")
    op.drop_table("ai_events")
    op.drop_table("ai_cache_entries")
    op.drop_table("ai_budgets")
    op.drop_table("ai_workspaces")
    with op.batch_alter_table("automation_jobs") as batch:
        batch.drop_constraint("ck_job_website_scope", type_="check")
        batch.create_check_constraint("ck_job_website_scope", "(job_type = 'research' AND website_id IS NULL) OR (job_type != 'research' AND website_id IS NOT NULL)")
