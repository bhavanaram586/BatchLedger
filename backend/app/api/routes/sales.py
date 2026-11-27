"""
Sales orders API routes: order capture, idempotent sync, admin inbox & approval.

Why this is designed this way:
Scopes `GET /orders` and `POST /orders` to own assigned customers when called by a
`salesman`, enriches inbox responses with live stock coverage and batch suggestions,
and locks approval decisions strictly to `admin`.
"""

from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, get_db, require_roles
from app.models.auth import User
from app.models.masters import Item, Recipe, RecipeLine, Sku
from app.models.sales import SalesOrder, SalesOrderLine
from app.schemas.sales import (
    CustomerSalesSummaryOut,
    LineCoverageOut,
    OrderDecisionRequest,
    SalesOrderCreate,
    SalesOrderLineOut,
    SalesOrderOut,
)
from app.services.sales import (
    LineDecisionInput,
    OrderLineInput,
    compute_line_coverage,
    decide_sales_order,
    place_sales_order,
)
from app.services.stock import InsufficientStockError

router = APIRouter(prefix="/sales", tags=["sales"])


def _order_query():
    return select(SalesOrder).options(
        joinedload(SalesOrder.customer),
        joinedload(SalesOrder.lines)
        .joinedload(SalesOrderLine.sku)
        .joinedload(Sku.finished_item)
        .joinedload(Item.base_uom),
        joinedload(SalesOrder.lines)
        .joinedload(SalesOrderLine.sku)
        .joinedload(Sku.pouch_item)
        .joinedload(Item.base_uom),
        joinedload(SalesOrder.lines)
        .joinedload(SalesOrderLine.sku)
        .joinedload(Sku.carton_item)
        .joinedload(Item.base_uom),
        joinedload(SalesOrder.lines)
        .joinedload(SalesOrderLine.sku)
        .joinedload(Sku.recipe)
        .joinedload(Recipe.lines)
        .joinedload(RecipeLine.item)
        .joinedload(Item.base_uom),
    )


def _serialize_order(db: Session, order: SalesOrder, replay: bool = False) -> SalesOrderOut:
    out = SalesOrderOut.model_validate(order)
    out.idempotent_replay = replay
    line_outs: list[SalesOrderLineOut] = []
    for orm_line, line_out in zip(order.lines, out.lines):
        cov = compute_line_coverage(db, orm_line)
        line_out.coverage = LineCoverageOut(
            on_hand=cov.on_hand,
            reserved=cov.reserved,
            available=cov.available,
            shortage=cov.shortage,
            suggested_batches=cov.suggested_batches,
            suggestion_text=cov.suggestion_text,
        )
        line_outs.append(line_out)
    out.lines = line_outs
    return out


@router.get("/orders", response_model=list[SalesOrderOut])
def list_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SalesOrderOut]:
    stmt = _order_query().order_by(SalesOrder.id.desc())
    if current_user.role.name == "salesman":
        stmt = stmt.where(SalesOrder.salesman_id == current_user.id)
    orders = list(db.scalars(stmt).unique().all())
    return [_serialize_order(db, o) for o in orders]


@router.post("/orders", response_model=SalesOrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: SalesOrderCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("salesman", "admin")),
) -> SalesOrderOut:
    try:
        order, is_replay = place_sales_order(
            db,
            client_uuid=payload.client_uuid.strip(),
            customer_id=payload.customer_id,
            order_date=payload.order_date,
            notes=payload.notes,
            lines=[OrderLineInput(sku_id=l.sku_id, ordered_qty=l.ordered_qty) for l in payload.lines],
            current_user=current_user,
        )
        if is_replay:
            response.status_code = status.HTTP_200_OK
        else:
            db.commit()
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    loaded = db.scalar(_order_query().where(SalesOrder.id == order.id))
    return _serialize_order(db, loaded, replay=is_replay)  # type: ignore[arg-type]


@router.post("/orders/{order_id}/decision", response_model=SalesOrderOut)
def approve_or_decide_order(
    order_id: int,
    payload: OrderDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> SalesOrderOut:
    try:
        order = decide_sales_order(
            db,
            order_id=order_id,
            action=payload.action,
            line_decisions=[
                LineDecisionInput(
                    line_id=d.line_id,
                    approved_qty=d.approved_qty,
                    unit_price_override=d.unit_price_override,
                    price_override_reason=d.price_override_reason,
                )
                for d in payload.lines
            ],
            admin_user_id=current_user.id,
        )
        db.commit()
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    loaded = db.scalar(_order_query().where(SalesOrder.id == order.id))
    return _serialize_order(db, loaded)  # type: ignore[arg-type]


@router.get("/my-summary", response_model=list[CustomerSalesSummaryOut])
def get_salesman_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("salesman", "admin", "owner", "auditor")),
) -> list[CustomerSalesSummaryOut]:
    stmt = _order_query()
    if current_user.role.name == "salesman":
        stmt = stmt.where(SalesOrder.salesman_id == current_user.id)
    orders = list(db.scalars(stmt).unique().all())

    by_cust: dict[int, dict] = {}
    for o in orders:
        if o.status == "REJECTED":
            continue
        entry = by_cust.setdefault(
            o.customer_id,
            {
                "customer_id": o.customer_id,
                "customer_name": o.customer.name,
                "order_count": 0,
                "qty": Decimal("0.0000"),
                "val": Decimal("0.00"),
            },
        )
        entry["order_count"] += 1
        for l in o.lines:
            q = Decimal(l.ordered_qty)
            entry["qty"] += q
            entry["val"] += (q * Decimal(l.unit_price)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return [
        CustomerSalesSummaryOut(
            customer_id=e["customer_id"],
            customer_name=e["customer_name"],
            order_count=e["order_count"],
            total_ordered_qty=e["qty"],
            total_ordered_value=e["val"],
        )
        for e in by_cust.values()
    ]
