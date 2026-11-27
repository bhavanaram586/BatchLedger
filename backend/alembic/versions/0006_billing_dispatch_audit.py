"""Invoices, credit notes, dispatches, doc_sequences, and audit_log tables

Revision ID: 0006_billing_dispatch_audit
Revises: 0005_sales_orders
Create Date: 2026-11-27 14:15:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_billing_dispatch_audit"
down_revision: Union[str, None] = "0005_sales_orders"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "doc_sequences",
        sa.Column("doc_type", sa.String(length=16), nullable=False),
        sa.Column("fy_label", sa.String(length=16), nullable=False),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("doc_type", "fy_label", name=op.f("pk_doc_sequences")),
    )

    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_no", sa.String(length=32), nullable=False),
        sa.Column("fy_label", sa.String(length=16), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("seller_gstin", sa.String(length=15), nullable=False),
        sa.Column("seller_state_code", sa.String(length=2), nullable=False),
        sa.Column("seller_state_name", sa.String(length=64), nullable=False),
        sa.Column("buyer_gstin", sa.String(length=15), nullable=False),
        sa.Column("place_of_supply_code", sa.String(length=2), nullable=False),
        sa.Column("place_of_supply_name", sa.String(length=64), nullable=False),
        sa.Column("taxable_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cgst_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("sgst_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igst_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("grand_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("amount_in_words", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_invoices_created_by_users")),
        sa.ForeignKeyConstraint(["customer_id"], ["parties.id"], name=op.f("fk_invoices_customer_id_parties")),
        sa.ForeignKeyConstraint(["order_id"], ["sales_orders.id"], name=op.f("fk_invoices_order_id_sales_orders")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoices")),
    )
    op.create_index(op.f("ix_invoices_created_by"), "invoices", ["created_by"], unique=False)
    op.create_index(op.f("ix_invoices_customer_id"), "invoices", ["customer_id"], unique=False)
    op.create_index(op.f("ix_invoices_fy_label"), "invoices", ["fy_label"], unique=False)
    op.create_index(op.f("ix_invoices_invoice_date"), "invoices", ["invoice_date"], unique=False)
    op.create_index(op.f("ix_invoices_invoice_no"), "invoices", ["invoice_no"], unique=True)
    op.create_index(op.f("ix_invoices_order_id"), "invoices", ["order_id"], unique=False)
    op.create_index(op.f("ix_invoices_status"), "invoices", ["status"], unique=False)

    op.create_table(
        "invoice_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("item_name", sa.String(length=128), nullable=False),
        sa.Column("hsn_code", sa.String(length=16), nullable=False),
        sa.Column("qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("taxable_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("gst_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name=op.f("fk_invoice_lines_invoice_id_invoices")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_invoice_lines_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice_lines")),
    )
    op.create_index(op.f("ix_invoice_lines_invoice_id"), "invoice_lines", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_invoice_lines_sku_id"), "invoice_lines", ["sku_id"], unique=False)

    op.create_table(
        "credit_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("credit_note_no", sa.String(length=32), nullable=False),
        sa.Column("fy_label", sa.String(length=16), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("credit_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("taxable_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("restock_fg", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_credit_notes_created_by_users")),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name=op.f("fk_credit_notes_invoice_id_invoices")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_credit_notes")),
    )
    op.create_index(op.f("ix_credit_notes_created_by"), "credit_notes", ["created_by"], unique=False)
    op.create_index(op.f("ix_credit_notes_credit_date"), "credit_notes", ["credit_date"], unique=False)
    op.create_index(op.f("ix_credit_notes_credit_note_no"), "credit_notes", ["credit_note_no"], unique=True)
    op.create_index(op.f("ix_credit_notes_fy_label"), "credit_notes", ["fy_label"], unique=False)
    op.create_index(op.f("ix_credit_notes_invoice_id"), "credit_notes", ["invoice_id"], unique=False)

    op.create_table(
        "dispatches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dispatch_no", sa.String(length=32), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=True),
        sa.Column("dispatch_date", sa.Date(), nullable=False),
        sa.Column("vehicle_notes", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_dispatches_created_by_users")),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name=op.f("fk_dispatches_invoice_id_invoices")),
        sa.ForeignKeyConstraint(["order_id"], ["sales_orders.id"], name=op.f("fk_dispatches_order_id_sales_orders")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispatches")),
    )
    op.create_index(op.f("ix_dispatches_created_by"), "dispatches", ["created_by"], unique=False)
    op.create_index(op.f("ix_dispatches_dispatch_date"), "dispatches", ["dispatch_date"], unique=False)
    op.create_index(op.f("ix_dispatches_dispatch_no"), "dispatches", ["dispatch_no"], unique=True)
    op.create_index(op.f("ix_dispatches_invoice_id"), "dispatches", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_dispatches_order_id"), "dispatches", ["order_id"], unique=False)

    op.create_table(
        "dispatch_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dispatch_id", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_dispatch_lines_batch_id_batches")),
        sa.ForeignKeyConstraint(["dispatch_id"], ["dispatches.id"], name=op.f("fk_dispatch_lines_dispatch_id_dispatches")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_dispatch_lines_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispatch_lines")),
    )
    op.create_index(op.f("ix_dispatch_lines_batch_id"), "dispatch_lines", ["batch_id"], unique=False)
    op.create_index(op.f("ix_dispatch_lines_dispatch_id"), "dispatch_lines", ["dispatch_id"], unique=False)
    op.create_index(op.f("ix_dispatch_lines_sku_id"), "dispatch_lines", ["sku_id"], unique=False)

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("table_name", sa.String(length=64), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("before_json", sa.Text(), nullable=True),
        sa.Column("after_json", sa.Text(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_audit_log_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index(op.f("ix_audit_log_record_id"), "audit_log", ["record_id"], unique=False)
    op.create_index(op.f("ix_audit_log_table_name"), "audit_log", ["table_name"], unique=False)
    op.create_index(op.f("ix_audit_log_user_id"), "audit_log", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_audit_log_user_id"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_table_name"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_record_id"), table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index(op.f("ix_dispatch_lines_sku_id"), table_name="dispatch_lines")
    op.drop_index(op.f("ix_dispatch_lines_dispatch_id"), table_name="dispatch_lines")
    op.drop_index(op.f("ix_dispatch_lines_batch_id"), table_name="dispatch_lines")
    op.drop_table("dispatch_lines")
    op.drop_index(op.f("ix_dispatches_order_id"), table_name="dispatches")
    op.drop_index(op.f("ix_dispatches_invoice_id"), table_name="dispatches")
    op.drop_index(op.f("ix_dispatches_dispatch_no"), table_name="dispatches")
    op.drop_index(op.f("ix_dispatches_dispatch_date"), table_name="dispatches")
    op.drop_index(op.f("ix_dispatches_created_by"), table_name="dispatches")
    op.drop_table("dispatches")
    op.drop_index(op.f("ix_credit_notes_invoice_id"), table_name="credit_notes")
    op.drop_index(op.f("ix_credit_notes_fy_label"), table_name="credit_notes")
    op.drop_index(op.f("ix_credit_notes_credit_note_no"), table_name="credit_notes")
    op.drop_index(op.f("ix_credit_notes_credit_date"), table_name="credit_notes")
    op.drop_index(op.f("ix_credit_notes_created_by"), table_name="credit_notes")
    op.drop_table("credit_notes")
    op.drop_index(op.f("ix_invoice_lines_sku_id"), table_name="invoice_lines")
    op.drop_index(op.f("ix_invoice_lines_invoice_id"), table_name="invoice_lines")
    op.drop_table("invoice_lines")
    op.drop_index(op.f("ix_invoices_status"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_order_id"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_invoice_no"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_invoice_date"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_fy_label"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_customer_id"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_created_by"), table_name="invoices")
    op.drop_table("invoices")
    op.drop_table("doc_sequences")
