"""
Owner Dashboard API routes.

Why this is designed this way:
Provides a single read-only executive snapshot endpoint for `owner` and `admin`,
keeping dashboard aggregation separate from transactional routes.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.services.dashboard import build_owner_dashboard

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/owner")
def get_owner_dashboard(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("owner", "admin")),
) -> dict:
    return build_owner_dashboard(db, target_date or date.today())
