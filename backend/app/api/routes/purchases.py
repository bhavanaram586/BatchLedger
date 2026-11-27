"""
Purchases / GRN API routes.

Why this is designed this way:
Allows `production` and `admin` to record supplier deliveries (GRNs) that immediately
update stock movements and moving weighted average cost inside one DB transaction,
while restricting `auditor` and `owner` to read-only access.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.models.masters import Item
from app.models.stock import Purchase, PurchaseLine
from app.schemas.stock import PurchaseCreate, PurchaseOut
from app.services.purchases import PurchaseLineInput, create_purchase_grn
from app.services.uom import UomConversionError

router = APIRouter(prefix="/purchases", tags=["purchases"])


@router.get("", response_model=list[PurchaseOut])
def list_purchases(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("production", "admin", "auditor", "owner")),
) -> list[Purchase]:
    stmt = (
        select(Purchase)
        .options(
            joinedload(Purchase.supplier),
            joinedload(Purchase.lines).joinedload(PurchaseLine.item).joinedload(Item.base_uom),
            joinedload(Purchase.lines).joinedload(PurchaseLine.uom),
        )
        .order_by(Purchase.id.desc())
    )
    return list(db.scalars(stmt).unique().all())


@router.post("", response_model=PurchaseOut, status_code=status.HTTP_201_CREATED)
def create_purchase(
    payload: PurchaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("production", "admin")),
) -> Purchase:
    try:
        purchase = create_purchase_grn(
            db,
            supplier_id=payload.supplier_id,
            purchase_date=payload.purchase_date,
            supplier_invoice_no=payload.supplier_invoice_no,
            notes=payload.notes,
            lines=[
                PurchaseLineInput(
                    item_id=l.item_id,
                    qty=l.qty,
                    uom_id=l.uom_id,
                    unit_rate=l.unit_rate,
                )
                for l in payload.lines
            ],
            user_id=current_user.id,
        )
        db.commit()
    except (ValueError, UomConversionError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return db.scalar(
        select(Purchase)
        .options(
            joinedload(Purchase.supplier),
            joinedload(Purchase.lines).joinedload(PurchaseLine.item).joinedload(Item.base_uom),
            joinedload(Purchase.lines).joinedload(PurchaseLine.uom),
        )
        .where(Purchase.id == purchase.id)
    )  # type: ignore[return-value]
