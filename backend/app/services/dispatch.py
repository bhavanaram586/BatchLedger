"""
FEFO Dispatch service.

Why this is designed this way:
Allocates finished-goods batches strictly First-Expired, First-Out (`ORDER BY
expiry_date ASC, id ASC` under row locks), records `DISPATCH` `OUT` movements in the
stock ledger, and releases the order's stock reservation atomically.
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.billing import Dispatch, DispatchLine, Invoice
from app.models.masters import Sku
from app.models.production import Batch
from app.models.sales import SalesOrder, SalesOrderLine
from app.services.audit import log_audit
from app.services.stock import InsufficientStockError, QTY_QUANT, lock_or_create_balance, record_movement


def _next_dispatch_no(db: Session) -> str:
    count = db.scalar(select(func.count(Dispatch.id))) or 0
    return f"DSP-{count + 1:04d}"


def dispatch_order(
    db: Session,
    *,
    order_id: int,
    dispatch_date: date,
    vehicle_notes: str,
    admin_user_id: int,
) -> Dispatch:
    order = db.scalar(
        select(SalesOrder)
        .options(
            joinedload(SalesOrder.lines).joinedload(SalesOrderLine.sku).joinedload(Sku.finished_item)
        )
        .where(SalesOrder.id == order_id)
    )
    if not order:
        raise ValueError(f"Unknown order_id={order_id}")
    if order.status not in {"APPROVED", "PARTIAL", "INVOICED"}:
        raise ValueError(f"Order {order.order_no} cannot be dispatched from status '{order.status}'")

    invoice = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
    dispatch = Dispatch(
        dispatch_no=_next_dispatch_no(db),
        order_id=order.id,
        invoice_id=invoice.id if invoice else None,
        dispatch_date=dispatch_date,
        vehicle_notes=vehicle_notes,
        created_by=admin_user_id,
    )
    db.add(dispatch)
    db.flush()

    any_dispatched = False
    for o_line in order.lines:
        to_dispatch = (Decimal(o_line.approved_qty) - Decimal(o_line.dispatched_qty)).quantize(
            QTY_QUANT, rounding=ROUND_HALF_UP
        )
        if to_dispatch <= Decimal("0"):
            continue
        any_dispatched = True

        # Lock FG balance and release reservation first (or alongside movement)
        bal = lock_or_create_balance(db, o_line.sku.finished_item_id)
        bal.qty_reserved = max(
            Decimal("0.0000"),
            (Decimal(bal.qty_reserved) - to_dispatch).quantize(QTY_QUANT, rounding=ROUND_HALF_UP),
        )

        # FEFO allocation across batches
        batches = list(
            db.scalars(
                select(Batch)
                .where(Batch.sku_id == o_line.sku_id, Batch.qty_remaining > Decimal("0"))
                .order_by(Batch.expiry_date.asc(), Batch.id.asc())
                .with_for_update()
            ).all()
        )
        remaining_needed = to_dispatch
        total_batch_avail = sum(Decimal(b.qty_remaining) for b in batches)
        if total_batch_avail < to_dispatch:
            raise InsufficientStockError(
                item_name=o_line.sku.finished_item.name,
                required=to_dispatch,
                available=total_batch_avail,
            )

        for batch in batches:
            if remaining_needed <= Decimal("0"):
                break
            take = min(remaining_needed, Decimal(batch.qty_remaining)).quantize(
                QTY_QUANT, rounding=ROUND_HALF_UP
            )
            batch.qty_remaining = (Decimal(batch.qty_remaining) - take).quantize(
                QTY_QUANT, rounding=ROUND_HALF_UP
            )
            db.add(
                DispatchLine(
                    dispatch_id=dispatch.id,
                    sku_id=o_line.sku_id,
                    batch_id=batch.id,
                    qty=take,
                )
            )
            record_movement(
                db,
                item_id=o_line.sku.finished_item_id,
                qty_delta=-take,
                movement_type="DISPATCH",
                source_doc_type="DISPATCH",
                source_doc_id=dispatch.id,
                user_id=admin_user_id,
                batch_no=batch.batch_no,
                notes=f"Dispatch {dispatch.dispatch_no} ({order.order_no})",
            )
            remaining_needed = (remaining_needed - take).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)

        o_line.dispatched_qty = (Decimal(o_line.dispatched_qty) + to_dispatch).quantize(
            QTY_QUANT, rounding=ROUND_HALF_UP
        )

    if not any_dispatched:
        raise ValueError("No remaining approved quantities to dispatch")

    old_status = order.status
    order.status = "DISPATCHED"
    db.flush()

    log_audit(
        db,
        table_name="dispatches",
        record_id=dispatch.id,
        action="DISPATCHED",
        user_id=admin_user_id,
        before={"order_status": old_status},
        after={"dispatch_no": dispatch.dispatch_no, "order_no": order.order_no},
    )
    return dispatch
