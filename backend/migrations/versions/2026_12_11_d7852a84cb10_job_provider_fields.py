"""Preserve provider source fidelity fields for ingested jobs.

Revision ID: d7852a84cb10
Revises: a41bc85f1d0a
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d7852a84cb10"
down_revision: Union[str, None] = "a41bc85f1d0a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("description_is_snippet", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("jobs", sa.Column("source_url", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("salary_is_predicted", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "salary_is_predicted")
    op.drop_column("jobs", "source_url")
    op.drop_column("jobs", "description_is_snippet")
