"""Overheads table for direct run and monthly kg-allocated costs

Revision ID: 0008_overheads
Revises: 0007_payments_and_allocations
Create Date: 2026-11-27 14:35:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_overheads"
down_revision: Union[str, None] = "0007_payments_and_allocations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "overheads",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("production_run_id", sa.Integer(), nullable=True),
        sa.Column("month_key", sa.String(length=7), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_overheads_created_by_users")),
        sa.ForeignKeyConstraint(["production_run_id"], ["production_runs.id"], name=op.f("fk_overheads_production_run_id_production_runs")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_overheads")),
    )
    op.create_index(op.f("ix_overheads_created_by"), "overheads", ["created_by"], unique=False)
    op.create_index(op.f("ix_overheads_month_key"), "overheads", ["month_key"], unique=False)
    op.create_index(op.f("ix_overheads_production_run_id"), "overheads", ["production_run_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_overheads_production_run_id"), table_name="overheads")
    op.drop_index(op.f("ix_overheads_month_key"), table_name="overheads")
    op.drop_index(op.f("ix_overheads_created_by"), table_name="overheads")
    op.drop_table("overheads")
