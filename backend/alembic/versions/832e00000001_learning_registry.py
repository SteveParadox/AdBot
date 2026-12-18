"""Native continuous learning tables."""
from alembic import op
import sqlalchemy as sa

revision = "832e00000001"
down_revision = "021a00000001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("learning_datasets",
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("dataset_id", sa.String(256), primary_key=True),
        sa.Column("version", sa.String(256), primary_key=True),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False))
    op.create_table("learning_consent",
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("granted_at", sa.Float(), nullable=False))
    op.create_table("learning_observations",
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("automation_jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False))
    op.create_table("learning_review_records",
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(24), primary_key=True),
        sa.Column("record_id", sa.String(64), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("owner", "kind", "record_id"))


def downgrade():
    for name in ("learning_review_records", "learning_observations", "learning_consent", "learning_datasets"):
        op.drop_table(name)
