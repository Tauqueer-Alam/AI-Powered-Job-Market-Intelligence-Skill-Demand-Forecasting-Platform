"""Track forecast frequency and separate weekly/monthly forecast keys.

Revision ID: e2a6f6403d19
Revises: d7852a84cb10
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e2a6f6403d19"
down_revision: Union[str, None] = "d7852a84cb10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("skill_demand_forecasts") as batch_op:
        batch_op.add_column(
            sa.Column("frequency", sa.String(length=12), server_default="monthly", nullable=False)
        )
        batch_op.drop_constraint("uq_skill_forecast_scope_version", type_="unique")
        batch_op.create_unique_constraint(
            "uq_skill_forecast_scope_version",
            ["skill_id", "target_period", "frequency", "region_code", "job_family", "model_version"],
        )
        batch_op.create_check_constraint(
            "ck_forecast_frequency",
            "frequency IN ('weekly', 'monthly')",
        )


def downgrade() -> None:
    with op.batch_alter_table("skill_demand_forecasts") as batch_op:
        batch_op.drop_constraint("ck_forecast_frequency", type_="check")
        batch_op.drop_constraint("uq_skill_forecast_scope_version", type_="unique")
        batch_op.create_unique_constraint(
            "uq_skill_forecast_scope_version",
            ["skill_id", "target_period", "region_code", "job_family", "model_version"],
        )
        batch_op.drop_column("frequency")
