"""Sales orders and sales order lines tables

Revision ID: 0005_sales_orders
Revises: 0004_production_and_batches
Create Date: 2026-11-27 14:05:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_sales_orders"
down_revision: Union[str, None] = "0004_production_and_batches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sales_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_no", sa.String(length=32), nullable=False),
        sa.Column("client_uuid", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("salesman_id", sa.Integer(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("credit_warning", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name=op.f("fk_sales_orders_approved_by_users")),
        sa.ForeignKeyConstraint(["customer_id"], ["parties.id"], name=op.f("fk_sales_orders_customer_id_parties")),
        sa.ForeignKeyConstraint(["salesman_id"], ["users.id"], name=op.f("fk_sales_orders_salesman_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_orders")),
    )
    op.create_index(op.f("ix_sales_orders_client_uuid"), "sales_orders", ["client_uuid"], unique=True)
    op.create_index(op.f("ix_sales_orders_customer_id"), "sales_orders", ["customer_id"], unique=False)
    op.create_index(op.f("ix_sales_orders_order_date"), "sales_orders", ["order_date"], unique=False)
    op.create_index(op.f("ix_sales_orders_order_no"), "sales_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_sales_orders_salesman_id"), "sales_orders", ["salesman_id"], unique=False)
    op.create_index(op.f("ix_sales_orders_status"), "sales_orders", ["status"], unique=False)

    op.create_table(
        "sales_order_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("ordered_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("approved_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("backorder_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("dispatched_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("price_override_reason", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["sales_orders.id"], name=op.f("fk_sales_order_lines_order_id_sales_orders")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_sales_order_lines_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_order_lines")),
    )
    op.create_index(op.f("ix_sales_order_lines_order_id"), "sales_order_lines", ["order_id"], unique=False)
    op.create_index(op.f("ix_sales_order_lines_sku_id"), "sales_order_lines", ["sku_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_sales_order_lines_sku_id"), table_name="sales_order_lines")
    op.drop_index(op.f("ix_sales_order_lines_order_id"), table_name="sales_order_lines")
    op.drop_table("sales_order_lines")
    op.drop_index(op.f("ix_sales_orders_status"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_salesman_id"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_order_no"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_order_date"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_customer_id"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_client_uuid"), table_name="sales_orders")
    op.drop_table("sales_orders")
