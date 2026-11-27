"""Production runs, issues, outputs, and FG batches tables

Revision ID: 0004_production_and_batches
Revises: 0003_stock_and_purchases
Create Date: 2026-11-27 13:52:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_production_and_batches"
down_revision: Union[str, None] = "0003_stock_and_purchases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "production_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_no", sa.String(length=32), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("batches_count", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("expected_packets", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("good_packets", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("yield_variance_pct", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("yield_flagged", sa.Boolean(), nullable=False),
        sa.Column("material_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("packaging_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("overhead_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cost_per_packet", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("fifo_cost_per_packet", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_production_runs_created_by_users")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_production_runs_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_runs")),
    )
    op.create_index(op.f("ix_production_runs_created_by"), "production_runs", ["created_by"], unique=False)
    op.create_index(op.f("ix_production_runs_run_date"), "production_runs", ["run_date"], unique=False)
    op.create_index(op.f("ix_production_runs_run_no"), "production_runs", ["run_no"], unique=True)
    op.create_index(op.f("ix_production_runs_sku_id"), "production_runs", ["sku_id"], unique=False)

    op.create_table(
        "production_issues",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("issue_category", sa.String(length=16), nullable=False),
        sa.Column("planned_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("actual_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("variance_pct", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("is_flagged", sa.Boolean(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=6), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_production_issues_item_id_items")),
        sa.ForeignKeyConstraint(["run_id"], ["production_runs.id"], name=op.f("fk_production_issues_run_id_production_runs")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_issues")),
    )
    op.create_index(op.f("ix_production_issues_item_id"), "production_issues", ["item_id"], unique=False)
    op.create_index(op.f("ix_production_issues_run_id"), "production_issues", ["run_id"], unique=False)

    op.create_table(
        "batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.String(length=64), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("production_run_id", sa.Integer(), nullable=True),
        sa.Column("mfg_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("qty_produced", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("qty_remaining", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["production_run_id"], ["production_runs.id"], name=op.f("fk_batches_production_run_id_production_runs")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_batches_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batches")),
    )
    op.create_index(op.f("ix_batches_batch_no"), "batches", ["batch_no"], unique=True)
    op.create_index(op.f("ix_batches_expiry_date"), "batches", ["expiry_date"], unique=False)
    op.create_index(op.f("ix_batches_production_run_id"), "batches", ["production_run_id"], unique=False)
    op.create_index(op.f("ix_batches_sku_id"), "batches", ["sku_id"], unique=False)

    op.create_table(
        "production_outputs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("good_packets", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("damaged_pouches", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("cartons_used", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("scrap_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_production_outputs_batch_id_batches")),
        sa.ForeignKeyConstraint(["run_id"], ["production_runs.id"], name=op.f("fk_production_outputs_run_id_production_runs")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_outputs")),
    )
    op.create_index(op.f("ix_production_outputs_batch_id"), "production_outputs", ["batch_id"], unique=False)
    op.create_index(op.f("ix_production_outputs_run_id"), "production_outputs", ["run_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_production_outputs_run_id"), table_name="production_outputs")
    op.drop_index(op.f("ix_production_outputs_batch_id"), table_name="production_outputs")
    op.drop_table("production_outputs")
    op.drop_index(op.f("ix_batches_sku_id"), table_name="batches")
    op.drop_index(op.f("ix_batches_production_run_id"), table_name="batches")
    op.drop_index(op.f("ix_batches_expiry_date"), table_name="batches")
    op.drop_index(op.f("ix_batches_batch_no"), table_name="batches")
    op.drop_table("batches")
    op.drop_index(op.f("ix_production_issues_run_id"), table_name="production_issues")
    op.drop_index(op.f("ix_production_issues_item_id"), table_name="production_issues")
    op.drop_table("production_issues")
    op.drop_index(op.f("ix_production_runs_sku_id"), table_name="production_runs")
    op.drop_index(op.f("ix_production_runs_run_no"), table_name="production_runs")
    op.drop_index(op.f("ix_production_runs_run_date"), table_name="production_runs")
    op.drop_index(op.f("ix_production_runs_created_by"), table_name="production_runs")
    op.drop_table("production_runs")
