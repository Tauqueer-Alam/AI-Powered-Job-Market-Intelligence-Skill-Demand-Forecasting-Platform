"""Add profile fields required by account setup.

Revision ID: a41bc85f1d0a
Revises: 96de18204822
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

revision: str = "a41bc85f1d0a"
down_revision: Union[str, None] = "96de18204822"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "user_profiles",
        "display_name",
        new_column_name="full_name",
        existing_type=sa.String(length=120),
        existing_nullable=True,
    )
    op.add_column("user_profiles", sa.Column("education", sa.Text(), nullable=True))
    op.add_column("user_profiles", sa.Column("experience", sa.Text(), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column(
            "career_interests",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("user_profiles", "career_interests")
    op.drop_column("user_profiles", "experience")
    op.drop_column("user_profiles", "education")
    op.alter_column(
        "user_profiles",
        "full_name",
        new_column_name="display_name",
        existing_type=sa.String(length=120),
        existing_nullable=True,
    )