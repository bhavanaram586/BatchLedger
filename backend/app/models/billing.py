"""
Billing, FY Document Sequences, FEFO Dispatch, Credit Notes, and Audit Log ORM models.

Why this is designed this way:
1. `doc_sequences` locks `(doc_type, fy_label)` via `SELECT ... FOR UPDATE` so Indian
   Financial Year invoice numbers (`INV/2026-27/0001`) reset cleanly on April 1 and
   never collide or skip under concurrency.
2. `invoices` and `invoice_lines` are immutable once posted; reversals happen strictly
   through `credit_notes`, with `audit_log` capturing before/after JSON snapshots.
3. `dispatch_lines` records exact FG `batch_id` allocations so FEFO deductions are
   traceable down to the manufacturing batch.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.masters import Party, Sku
from app.models.production import Batch
from app.models.sales import SalesOrder


class DocSequence(Base):
    __tablename__ = "doc_sequences"

    doc_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    fy_label: Mapped[str] = mapped_column(String(16), primary_key=True)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    fy_label: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), nullable=False, index=True)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    seller_gstin: Mapped[str] = mapped_column(String(15), nullable=False)
    seller_state_code: Mapped[str] = mapped_column(String(2), nullable=False)
    seller_state_name: Mapped[str] = mapped_column(String(64), nullable=False)
    buyer_gstin: Mapped[str] = mapped_column(String(15), nullable=False, default="")
    place_of_supply_code: Mapped[str] = mapped_column(String(2), nullable=False)
    place_of_supply_name: Mapped[str] = mapped_column(String(64), nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cgst_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sgst_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    igst_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    amount_in_words: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="POSTED", index=True
    )  # POSTED | PARTIALLY_CREDITED | CREDITED
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    order: Mapped[SalesOrder] = relationship()
    customer: Mapped[Party] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLine.id",
    )
    credit_notes: Mapped[list["CreditNote"]] = relationship(
        back_populates="invoice",
        order_by="CreditNote.id",
    )


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(128), nullable=False)
    hsn_code: Mapped[str] = mapped_column(String(16), nullable=False)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    cgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    igst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="lines")
    sku: Mapped[Sku] = relationship()


class CreditNote(Base):
    __tablename__ = "credit_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    credit_note_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    fy_label: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), nullable=False, index=True)
    credit_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sgst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    igst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    restock_fg: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    invoice: Mapped[Invoice] = relationship(back_populates="credit_notes")


class Dispatch(Base):
    __tablename__ = "dispatches"

    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), nullable=False, index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), nullable=True, index=True)
    dispatch_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    vehicle_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    order: Mapped[SalesOrder] = relationship()
    lines: Mapped[list["DispatchLine"]] = relationship(
        back_populates="dispatch",
        cascade="all, delete-orphan",
        order_by="DispatchLine.id",
    )


class DispatchLine(Base):
    __tablename__ = "dispatch_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_id: Mapped[int] = mapped_column(ForeignKey("dispatches.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), nullable=False, index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)

    dispatch: Mapped[Dispatch] = relationship(back_populates="lines")
    sku: Mapped[Sku] = relationship()
    batch: Mapped[Batch] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    table_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    record_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    before_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
