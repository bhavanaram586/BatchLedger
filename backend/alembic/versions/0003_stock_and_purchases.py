"""Stock ledger, stock balances, and purchases/GRN tables

Revision ID: 0003_stock_and_purchases
Revises: 0002_masters_and_uoms
Create Date: 2026-11-27 13:45:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_stock_and_purchases"
down_revision: Union[str, None] = "0002_masters_and_uoms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.String(length=64), nullable=True),
        sa.Column("qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=6), nullable=False),
        sa.Column("value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("movement_type", sa.String(length=24), nullable=False),
        sa.Column("source_doc_type", sa.String(length=32), nullable=False),
        sa.Column("source_doc_id", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_stock_movements_item_id_items")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_stock_movements_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movements")),
    )
    op.create_index(op.f("ix_stock_movements_batch_no"), "stock_movements", ["batch_no"], unique=False)
    op.create_index("ix_stock_movements_item_created", "stock_movements", ["item_id", "created_at"], unique=False)
    op.create_index(op.f("ix_stock_movements_item_id"), "stock_movements", ["item_id"], unique=False)
    op.create_index(op.f("ix_stock_movements_movement_type"), "stock_movements", ["movement_type"], unique=False)
    op.create_index("ix_stock_movements_source_doc", "stock_movements", ["source_doc_type", "source_doc_id"], unique=False)
    op.create_index(op.f("ix_stock_movements_user_id"), "stock_movements", ["user_id"], unique=False)

    op.create_table(
        "stock_balances",
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("qty_on_hand", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("qty_reserved", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("avg_unit_cost", sa.Numeric(precision=14, scale=6), nullable=False),
        sa.Column("total_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_stock_balances_item_id_items")),
        sa.PrimaryKeyConstraint("item_id", name=op.f("pk_stock_balances")),
    )

    op.create_table(
        "purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("grn_no", sa.String(length=32), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("supplier_invoice_no", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_purchases_created_by_users")),
        sa.ForeignKeyConstraint(["supplier_id"], ["parties.id"], name=op.f("fk_purchases_supplier_id_parties")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
    )
    op.create_index(op.f("ix_purchases_created_by"), "purchases", ["created_by"], unique=False)
    op.create_index(op.f("ix_purchases_grn_no"), "purchases", ["grn_no"], unique=True)
    op.create_index(op.f("ix_purchases_purchase_date"), "purchases", ["purchase_date"], unique=False)
    op.create_index(op.f("ix_purchases_supplier_id"), "purchases", ["supplier_id"], unique=False)

    op.create_table(
        "purchase_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("uom_id", sa.Integer(), nullable=False),
        sa.Column("base_qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_rate", sa.Numeric(precision=14, scale=6), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_purchase_lines_item_id_items")),
        sa.ForeignKeyConstraint(["purchase_id"], ["purchases.id"], name=op.f("fk_purchase_lines_purchase_id_purchases")),
        sa.ForeignKeyConstraint(["uom_id"], ["uoms.id"], name=op.f("fk_purchase_lines_uom_id_uoms")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_lines")),
    )
    op.create_index(op.f("ix_purchase_lines_item_id"), "purchase_lines", ["item_id"], unique=False)
    op.create_index(op.f("ix_purchase_lines_purchase_id"), "purchase_lines", ["purchase_id"], unique=False)
    op.create_index(op.f("ix_purchase_lines_uom_id"), "purchase_lines", ["uom_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_purchase_lines_uom_id"), table_name="purchase_lines")
    op.drop_index(op.f("ix_purchase_lines_purchase_id"), table_name="purchase_lines")
    op.drop_index(op.f("ix_purchase_lines_item_id"), table_name="purchase_lines")
    op.drop_table("purchase_lines")
    op.drop_index(op.f("ix_purchases_supplier_id"), table_name="purchases")
    op.drop_index(op.f("ix_purchases_purchase_date"), table_name="purchases")
    op.drop_index(op.f("ix_purchases_grn_no"), table_name="purchases")
    op.drop_index(op.f("ix_purchases_created_by"), table_name="purchases")
    op.drop_table("purchases")
    op.drop_table("stock_balances")
    op.drop_index(op.f("ix_stock_movements_user_id"), table_name="stock_movements")
    op.drop_index("ix_stock_movements_source_doc", table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_movement_type"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_item_id"), table_name="stock_movements")
    op.drop_index("ix_stock_movements_item_created", table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_batch_no"), table_name="stock_movements")
    op.drop_table("stock_movements")
