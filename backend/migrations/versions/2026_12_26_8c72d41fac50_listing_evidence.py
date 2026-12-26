"""Daily feed coverage, listing lifecycle and MiniLM vectors."""
from alembic import op
import sqlalchemy as sa

revision = "8c72d41fac50"
down_revision = "3192c1d778b9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("missing_since", sa.Date()))
    op.add_column("jobs", sa.Column("removed_at", sa.DateTime(timezone=True)))
    op.add_column("jobs", sa.Column("work_mode", sa.String(20)))
    op.create_table(
        "feed_checks",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("source", sa.String(80), primary_key=True),
        sa.Column("board", sa.String(80), primary_key=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("listings", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(100)),
    )
    op.create_table(
        "job_embeddings",
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("vector", sa.LargeBinary(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("job_embeddings")
    op.drop_table("feed_checks")
    for col in ("work_mode", "removed_at", "missing_since"):
        op.drop_column("jobs", col)
