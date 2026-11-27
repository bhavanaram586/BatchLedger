"""
Sales Order and Sales Order Line ORM models.

Why this is designed this way:
Models `OrderPlaced` and `OrderApproved` around an idempotent `client_uuid` (for
offline mobile sync) and explicit `ordered_qty`, `approved_qty`, `backorder_qty`,
and `dispatched_qty` columns so partial approvals, stock reservations, and
shortage backorders remain auditable without mutating the customer's original ask.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.auth import User
from app.models.masters import Party, Sku


class SalesOrder(Base):
    __tablename__ = "sales_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    client_uuid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), nullable=False, index=True)
    salesman_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="SUBMITTED", index=True
    )  # SUBMITTED | APPROVED | PARTIAL | HOLD | REJECTED | INVOICED | DISPATCHED
    credit_warning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    customer: Mapped[Party] = relationship(foreign_keys=[customer_id])
    salesman: Mapped[User] = relationship(foreign_keys=[salesman_id])
    lines: Mapped[list["SalesOrderLine"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="SalesOrderLine.id",
    )


class SalesOrderLine(Base):
    __tablename__ = "sales_order_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    ordered_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    approved_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    backorder_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    dispatched_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    price_override_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")

    order: Mapped[SalesOrder] = relationship(back_populates="lines")
    sku: Mapped[Sku] = relationship()
