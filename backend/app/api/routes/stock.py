"""
Stock ledger, balances, reconciliation, and adjustment API routes.

Why this is designed this way:
Exposes read-only stock visibility (`on_hand`, `reserved`, `available`) and item
ledger history while locking `adjust` writes to `admin` and `production`, and providing
an explicit reconciliation endpoint proving `stock_balances` equals `SUM(stock_movements)`.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, get_db, require_roles
from app.models.auth import User
from app.models.masters import Item
from app.models.stock import StockBalance
from app.schemas.stock import StockAdjustRequest, StockBalanceOut, StockMovementOut
from app.services.stock import (
    InsufficientStockError,
    get_item_ledger,
    reconcile_stock_ledger,
    record_movement,
)

router = APIRouter(prefix="/stock", tags=["stock"])


@router.get("/balances", response_model=list[StockBalanceOut])
def list_stock_balances(
    item_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[StockBalanceOut]:
    stmt = (
        select(Item, StockBalance)
        .outerjoin(StockBalance, StockBalance.item_id == Item.id)
        .options(joinedload(Item.base_uom))
        .order_by(Item.id)
    )
    if item_type:
        stmt = stmt.where(Item.item_type == item_type)

    rows = db.execute(stmt).all()
    result: list[StockBalanceOut] = []
    for item, bal in rows:
        on_hand = Decimal(bal.qty_on_hand) if bal else Decimal("0.0000")
        reserved = Decimal(bal.qty_reserved) if bal else Decimal("0.0000")
        available = on_hand - reserved
        avg_cost = Decimal(bal.avg_unit_cost) if bal else Decimal("0.000000")
        total_val = Decimal(bal.total_value) if bal else Decimal("0.00")
        result.append(
            StockBalanceOut(
                item_id=item.id,
                sku_code=item.sku_code,
                item_name=item.name,
                item_type=item.item_type,
                base_uom_code=item.base_uom.code,
                qty_on_hand=on_hand,
                qty_reserved=reserved,
                qty_available=available,
                avg_unit_cost=avg_cost,
                total_value=total_val,
                reorder_level=item.reorder_level,
                is_low_stock=available <= Decimal(item.reorder_level),
            )
        )
    return result


@router.get("/movements", response_model=list[StockMovementOut])
def list_item_movements(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[StockMovementOut]:
    if not db.get(Item, item_id):
        raise HTTPException(status_code=404, detail="Item not found")
    views = get_item_ledger(db, item_id)
    return [
        StockMovementOut(
            id=v.movement.id,
            item_id=v.movement.item_id,
            batch_no=v.movement.batch_no,
            qty=v.movement.qty,
            unit_cost=v.movement.unit_cost,
            value=v.movement.value,
            movement_type=v.movement.movement_type,
            source_doc_type=v.movement.source_doc_type,
            source_doc_id=v.movement.source_doc_id,
            notes=v.movement.notes,
            user_id=v.movement.user_id,
            created_at=v.movement.created_at,
            running_balance=v.running_balance,
        )
        for v in views
    ]


@router.get("/reconcile")
def reconcile_ledger(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "owner", "auditor", "production")),
) -> dict:
    return reconcile_stock_ledger(db)


@router.post("/adjust", response_model=StockMovementOut, status_code=status.HTTP_201_CREATED)
def adjust_stock(
    payload: StockAdjustRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "production")),
) -> StockMovementOut:
    try:
        mov = record_movement(
            db,
            item_id=payload.item_id,
            qty_delta=payload.qty_delta,
            movement_type="ADJUSTMENT",
            source_doc_type="ADJUSTMENT",
            source_doc_id=0,
            user_id=current_user.id,
            unit_cost=payload.unit_cost,
            notes=payload.reason.strip(),
        )
        mov.source_doc_id = mov.id
        db.commit()
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ledger = get_item_ledger(db, payload.item_id)
    running = ledger[-1].running_balance if ledger else mov.qty
    return StockMovementOut(
        id=mov.id,
        item_id=mov.item_id,
        batch_no=mov.batch_no,
        qty=mov.qty,
        unit_cost=mov.unit_cost,
        value=mov.value,
        movement_type=mov.movement_type,
        source_doc_type=mov.source_doc_type,
        source_doc_id=mov.source_doc_id,
        notes=mov.notes,
        user_id=mov.user_id,
        created_at=mov.created_at,
        running_balance=running,
    )
