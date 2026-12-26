"""Record comparable daily board counts and shared provider budgets."""
from alembic import op
import sqlalchemy as sa

revision = "3192c1d778b9"
down_revision = "e2a6f6403d19"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "board_observations",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("board", sa.String(80), primary_key=True),
        sa.Column("listings", sa.Integer(), nullable=False),
    )
    op.create_table(
        "daily_usage",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("scope", sa.String(100), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("daily_usage")
    op.drop_table("board_observations")
