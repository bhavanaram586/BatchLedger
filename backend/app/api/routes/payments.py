"""
Payments, allocations, and customer ageing API routes.

Why this is designed this way:
Restricts recording customer receipts to `admin`, allows `auditor` and `owner`
read-only access to payment history and ageing buckets (`0-30`, `31-60`, `61-90`, `90+`).
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.models.payments import Payment
from app.schemas.payments import CustomerAgeingOut, PaymentCreate, PaymentOut
from app.services.payments import AllocationInput, compute_customer_ageing, record_payment

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("", response_model=list[PaymentOut])
def list_payments(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> list[Payment]:
    stmt = (
        select(Payment)
        .options(joinedload(Payment.customer), joinedload(Payment.allocations))
        .order_by(Payment.id.desc())
    )
    return list(db.scalars(stmt).unique().all())


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def create_payment(
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> Payment:
    try:
        pay = record_payment(
            db,
            customer_id=payload.customer_id,
            payment_date=payload.payment_date,
            amount=payload.amount,
            mode=payload.mode,
            reference=payload.reference,
            notes=payload.notes,
            allocations=[
                AllocationInput(invoice_id=a.invoice_id, allocated_amount=a.allocated_amount)
                for a in payload.allocations
            ],
            admin_user_id=current_user.id,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return db.scalar(
        select(Payment)
        .options(joinedload(Payment.customer), joinedload(Payment.allocations))
        .where(Payment.id == pay.id)
    )  # type: ignore[return-value]


@router.get("/ageing", response_model=list[CustomerAgeingOut])
def get_ageing(
    as_of_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> list[CustomerAgeingOut]:
    rows = compute_customer_ageing(db, as_of_date or date.today())
    return [CustomerAgeingOut(**row.__dict__) for row in rows]
