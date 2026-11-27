"""
Production runs and finished-goods batches API routes.

Why this is designed this way:
Restricts creating production runs to `production` and `admin`, exposes full
run variance and batch expiry data to `auditor` and `owner` read-only, and translates
domain stock errors cleanly into HTTP 409 Conflict responses.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.models.masters import Item, Recipe, RecipeLine, Sku
from app.models.production import Batch, ProductionIssue, ProductionOutput, ProductionRun
from app.schemas.production import BatchOut, ProductionRunCreate, ProductionRunOut
from app.services.production import RawIssueInput, create_production_run
from app.services.stock import InsufficientStockError
from app.services.stretch import build_production_plan

router = APIRouter(prefix="/production", tags=["production"])


def _run_query():
    return select(ProductionRun).options(
        joinedload(ProductionRun.sku).joinedload(Sku.finished_item).joinedload(Item.base_uom),
        joinedload(ProductionRun.sku).joinedload(Sku.pouch_item).joinedload(Item.base_uom),
        joinedload(ProductionRun.sku).joinedload(Sku.carton_item).joinedload(Item.base_uom),
        joinedload(ProductionRun.sku)
        .joinedload(Sku.recipe)
        .joinedload(Recipe.lines)
        .joinedload(RecipeLine.item)
        .joinedload(Item.base_uom),
        joinedload(ProductionRun.issues).joinedload(ProductionIssue.item).joinedload(Item.base_uom),
        joinedload(ProductionRun.output).joinedload(ProductionOutput.batch),
    )


@router.get("/runs", response_model=list[ProductionRunOut])
def list_runs(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "auditor", "owner")),
) -> list[ProductionRun]:
    return list(db.scalars(_run_query().order_by(ProductionRun.id.desc())).unique().all())


@router.post("/runs", response_model=ProductionRunOut, status_code=status.HTTP_201_CREATED)
def create_run(
    payload: ProductionRunCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("production", "admin")),
) -> ProductionRun:
    try:
        run = create_production_run(
            db,
            sku_id=payload.sku_id,
            batches_count=payload.batches_count,
            run_date=payload.run_date,
            raw_issues=[RawIssueInput(item_id=r.item_id, actual_qty=r.actual_qty) for r in payload.raw_issues],
            good_packets=payload.good_packets,
            damaged_pouches=payload.damaged_pouches,
            cartons_used=payload.cartons_used,
            scrap_kg=payload.scrap_kg,
            notes=payload.notes,
            user_id=current_user.id,
        )
        db.commit()
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return db.scalar(_run_query().where(ProductionRun.id == run.id))  # type: ignore[return-value]


@router.get("/batches", response_model=list[BatchOut])
def list_batches(
    sku_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "auditor", "owner")),
) -> list[Batch]:
    stmt = select(Batch).order_by(Batch.expiry_date.asc(), Batch.id.asc())
    if sku_id is not None:
        stmt = stmt.where(Batch.sku_id == sku_id)
    return list(db.scalars(stmt).all())


@router.get("/plan")
def get_production_plan(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "owner", "auditor")),
) -> dict:
    return build_production_plan(db)
