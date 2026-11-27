"""
Factory Overheads ORM model (direct run overheads and monthly pooled overheads).

Why this is designed this way:
Allows floor supervisors or admins to tag overheads directly to a single run
(`production_run_id` set) or enter a monthly factory bill (`production_run_id` NULL,
keyed by `month_key`) that allocates proportionally by kg of good output.
"""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.production import ProductionRun


class Overhead(Base):
    __tablename__ = "overheads"

    id: Mapped[int] = mapped_column(primary_key=True)
    production_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("production_runs.id"), nullable=True, index=True
    )
    month_key: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM
    category: Mapped[str] = mapped_column(String(24), nullable=False)  # LABOUR | GAS_POWER | OTHER
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    production_run: Mapped[ProductionRun | None] = relationship()
