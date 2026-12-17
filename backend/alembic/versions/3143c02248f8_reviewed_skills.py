"""Scoped declarative skills and reversible memory usefulness feedback."""
from alembic import op
import sqlalchemy as sa

revision = "3143c02248f8"
down_revision = "2143c02248f7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("memory_policies", sa.Column("skill_sequence", sa.Integer(), server_default="0", nullable=False))
    op.add_column("knowledge_memories", sa.Column("usefulness", sa.Integer(), server_default="0", nullable=False))
    op.create_table(
        "skill_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("website_id", sa.String(36), sa.ForeignKey("websites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("episode_id", sa.String(36), sa.ForeignKey("knowledge_memories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_job_id", sa.String(36), sa.ForeignKey("automation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("skill_id", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("reviewed_at", sa.Float(), nullable=True),
        sa.Column("last_action", sa.String(16), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.UniqueConstraint("owner", "version"),
        sa.UniqueConstraint("owner", "source_job_id"),
        sa.CheckConstraint("state in ('candidate', 'active', 'superseded', 'retired')", name="ck_skill_state"),
    )
    op.create_index("ix_skill_revisions_episode_id", "skill_revisions", ["episode_id"])
    op.create_index("ix_skill_active", "skill_revisions", ["owner", "skill_id"], unique=True,
                    sqlite_where=sa.text("state = 'active'"), postgresql_where=sa.text("state = 'active'"))


def downgrade():
    op.drop_table("skill_revisions")
    op.drop_column("knowledge_memories", "usefulness")
    op.drop_column("memory_policies", "skill_sequence")
