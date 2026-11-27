"""
Overheads and Production Costing API routes.

Why this is designed this way:
Allows `production` and `admin` to record direct or monthly overheads, triggers
immediate recalculation of Weighted Average and FIFO comparison costing per run,
and exposes costing breakdowns read-only to `auditor` and `owner`.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.models.costing import Overhead
from app.schemas.costing import OverheadCreate, OverheadOut, RunCostSummaryOut
from app.services.costing import add_overhead, get_all_run_costing

router = APIRouter(prefix="/costing", tags=["costing"])


@router.get("/overheads", response_model=list[OverheadOut])
def list_overheads(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "auditor", "owner")),
) -> list[Overhead]:
    return list(db.scalars(select(Overhead).order_by(Overhead.id.desc())).all())


@router.post("/overheads", response_model=OverheadOut, status_code=status.HTTP_201_CREATED)
def create_overhead(
    payload: OverheadCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("production", "admin")),
) -> Overhead:
    try:
        oh = add_overhead(
            db,
            production_run_id=payload.production_run_id,
            month_key=payload.month_key,
            category=payload.category,
            amount=payload.amount,
            notes=payload.notes,
            user_id=current_user.id,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(oh)
    return oh


@router.get("/runs", response_model=list[RunCostSummaryOut])
def list_run_costing(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "auditor", "owner")),
) -> list[RunCostSummaryOut]:
    rows = get_all_run_costing(db)
    db.commit()
    return [RunCostSummaryOut(**r.__dict__) for r in rows]
