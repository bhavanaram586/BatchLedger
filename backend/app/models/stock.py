"""
Stock movement ledger, cached stock balances, and Purchase/GRN ORM models.

Why this is designed this way:
Inventory truth resides in the append-only `stock_movements` table. `stock_balances`
is maintained purely as a transactional projection updated under row locks
(`SELECT ... FOR UPDATE`) inside the exact same DB transaction as each movement,
and verified via an explicit reconciliation check against `SUM(stock_movements.qty)`.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.masters import Item, Party, Uom


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        Index("ix_stock_movements_item_created", "item_id", "created_at"),
        Index("ix_stock_movements_source_doc", "source_doc_type", "source_doc_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    batch_no: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)  # signed in base UoM
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)  # signed value
    movement_type: Mapped[str] = mapped_column(
        String(24), nullable=False, index=True
    )  # OPENING | PURCHASE | PROD_ISSUE | PROD_OUTPUT | DISPATCH | ADJUSTMENT | CREDIT_RETURN
    source_doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_doc_id: Mapped[int] = mapped_column(nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    item: Mapped[Item] = relationship()


class StockBalance(Base):
    __tablename__ = "stock_balances"

    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    qty_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    qty_reserved: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    avg_unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False, default=Decimal("0.000000"))
    total_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    item: Mapped[Item] = relationship()


class Purchase(Base):
    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    grn_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), nullable=False, index=True)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    supplier_invoice_no: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    supplier: Mapped[Party] = relationship()
    lines: Mapped[list["PurchaseLine"]] = relationship(
        back_populates="purchase",
        cascade="all, delete-orphan",
        order_by="PurchaseLine.id",
    )


class PurchaseLine(Base):
    __tablename__ = "purchase_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    uom_id: Mapped[int] = mapped_column(ForeignKey("uoms.id"), nullable=False, index=True)
    base_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_rate: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    purchase: Mapped[Purchase] = relationship(back_populates="lines")
    item: Mapped[Item] = relationship()
    uom: Mapped[Uom] = relationship()
