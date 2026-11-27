"""
Production Run, Issue, Output, and Finished-Goods Batch ORM models.

Why this is designed this way:
Captures both planned BOM targets and actual floor consumption/output per run so
raw-material, yield, and packaging variances are stored as immutable historical facts,
and links every finished output to a dated `Batch` for shelf-life and FEFO dispatch.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.masters import Item, Sku


class ProductionRun(Base):
    __tablename__ = "production_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    batches_count: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    run_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    expected_packets: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    good_packets: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    yield_variance_pct: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    yield_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    material_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    packaging_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    overhead_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    total_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    cost_per_packet: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    fifo_cost_per_packet: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    sku: Mapped[Sku] = relationship()
    issues: Mapped[list["ProductionIssue"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="ProductionIssue.id",
    )
    output: Mapped["ProductionOutput | None"] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ProductionIssue(Base):
    __tablename__ = "production_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("production_runs.id"), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    issue_category: Mapped[str] = mapped_column(String(16), nullable=False)  # RAW | PACKING
    planned_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    actual_qty: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    variance_pct: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    is_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    run: Mapped[ProductionRun] = relationship(back_populates="issues")
    item: Mapped[Item] = relationship()


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    production_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("production_runs.id"), nullable=True, index=True
    )
    mfg_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    qty_produced: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    qty_remaining: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    sku: Mapped[Sku] = relationship()


class ProductionOutput(Base):
    __tablename__ = "production_outputs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("production_runs.id"), unique=True, nullable=False, index=True
    )
    good_packets: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    damaged_pouches: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    cartons_used: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    scrap_kg: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), nullable=False, index=True)

    run: Mapped[ProductionRun] = relationship(back_populates="output")
    batch: Mapped[Batch] = relationship()
