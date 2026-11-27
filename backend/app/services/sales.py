"""
Sales order entry, stock reservation, shortage analysis, and approval service.

Why this is designed this way:
1. Deduplicates mobile/offline submissions via `client_uuid` before inserting.
2. Snapshots `unit_price` at `OrderPlaced` while allowing controlled admin overrides
   only when a reason is provided.
3. Reserves available FG stock (`on_hand - reserved`) under `SELECT ... FOR UPDATE`
   at `OrderApproved` / `PARTIAL` so concurrent approvals cannot over-promise stock,
   and generates concrete batch suggestions when stock is short.
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.auth import User
from app.models.masters import Party, Recipe, Sku
from app.models.sales import SalesOrder, SalesOrderLine
from app.models.stock import StockBalance
from app.services.bom import expected_packets_per_batch, resolve_selling_price
from app.services.audit import log_audit
from app.services.stock import InsufficientStockError, MONEY_QUANT, QTY_QUANT, lock_or_create_balance


@dataclass(frozen=True)
class OrderLineInput:
    sku_id: int
    ordered_qty: Decimal


@dataclass(frozen=True)
class LineDecisionInput:
    line_id: int
    approved_qty: Decimal | None = None
    unit_price_override: Decimal | None = None
    price_override_reason: str = ""


@dataclass(frozen=True)
class LineCoverage:
    on_hand: Decimal
    reserved: Decimal
    available: Decimal
    shortage: Decimal
    suggested_batches: int
    suggestion_text: str


def _next_order_no(db: Session) -> str:
    count = db.scalar(select(func.count(SalesOrder.id))) or 0
    return f"ORD-{count + 1:04d}"


def place_sales_order(
    db: Session,
    *,
    client_uuid: str,
    customer_id: int,
    order_date: date,
    notes: str,
    lines: list[OrderLineInput],
    current_user: User,
) -> tuple[SalesOrder, bool]:
    existing = db.scalar(
        select(SalesOrder)
        .options(
            joinedload(SalesOrder.customer),
            joinedload(SalesOrder.salesman),
            joinedload(SalesOrder.lines).joinedload(SalesOrderLine.sku).joinedload(Sku.finished_item),
        )
        .where(SalesOrder.client_uuid == client_uuid)
    )
    if existing:
        return existing, True

    customer = db.get(Party, customer_id)
    if not customer or customer.party_type != "CUSTOMER":
        raise ValueError("customer_id must reference an existing CUSTOMER party")
    if current_user.role.name == "salesman" and customer.salesman_id != current_user.id:
        raise PermissionError("Salesman can only place orders for own assigned customers")
    if not lines:
        raise ValueError("Order must contain at least one SKU line")

    order = SalesOrder(
        order_no=_next_order_no(db),
        client_uuid=client_uuid,
        customer_id=customer_id,
        salesman_id=current_user.id,
        order_date=order_date,
        status="SUBMITTED",
        notes=notes,
    )
    db.add(order)
    db.flush()

    for line_in in lines:
        sku = db.get(Sku, line_in.sku_id)
        if not sku:
            raise ValueError(f"Unknown sku_id={line_in.sku_id}")
        qty_dec = Decimal(line_in.ordered_qty).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        if qty_dec <= Decimal("0"):
            raise ValueError("ordered_qty must be positive")
        unit_price = resolve_selling_price(db, sku, customer_id=customer_id)
        db.add(
            SalesOrderLine(
                order_id=order.id,
                sku_id=sku.id,
                ordered_qty=qty_dec,
                approved_qty=Decimal("0.0000"),
                backorder_qty=Decimal("0.0000"),
                dispatched_qty=Decimal("0.0000"),
                unit_price=unit_price,
            )
        )

    db.flush()
    return order, False


def compute_line_coverage(db: Session, line: SalesOrderLine) -> LineCoverage:
    sku = line.sku
    bal = db.get(StockBalance, sku.finished_item_id)
    on_hand = Decimal(bal.qty_on_hand) if bal else Decimal("0.0000")
    reserved = Decimal(bal.qty_reserved) if bal else Decimal("0.0000")
    available = (on_hand - reserved).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)

    target_qty = Decimal(line.ordered_qty)
    shortage = max(Decimal("0.0000"), (target_qty - available).quantize(QTY_QUANT, rounding=ROUND_HALF_UP))
    suggested_batches = 0
    suggestion_text = ""
    if shortage > Decimal("0"):
        per_batch = expected_packets_per_batch(sku.recipe.output_qty_kg, sku.pack_size_g)
        suggested_batches = int((shortage / per_batch).to_integral_value(rounding=ROUND_CEILING))
        short_disp = int(shortage) if shortage == shortage.to_integral_value() else shortage
        batch_word = "batch" if suggested_batches == 1 else "batches"
        suggestion_text = (
            f"short {short_disp} packets -> {suggested_batches} {batch_word} of {sku.finished_item.name}"
        )

    return LineCoverage(
        on_hand=on_hand,
        reserved=reserved,
        available=available,
        shortage=shortage,
        suggested_batches=suggested_batches,
        suggestion_text=suggestion_text,
    )


def _check_credit_warning(db: Session, order: SalesOrder) -> str:
    if order.customer.credit_limit is None:
        return ""
    from app.services.payments import get_customer_outstanding

    limit = Decimal(order.customer.credit_limit)
    existing_out = get_customer_outstanding(db, order.customer_id)
    est_total = sum(
        (Decimal(l.ordered_qty) * Decimal(l.unit_price)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        for l in order.lines
    )
    projected = (existing_out + est_total).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if projected > limit:
        return (
            f"Credit limit warning: outstanding ₹{existing_out} + order ₹{est_total} = ₹{projected} exceeds limit ₹{limit}"
        )
    return ""


def decide_sales_order(
    db: Session,
    *,
    order_id: int,
    action: str,
    line_decisions: list[LineDecisionInput],
    admin_user_id: int,
) -> SalesOrder:
    order = db.scalar(
        select(SalesOrder)
        .options(
            joinedload(SalesOrder.customer),
            joinedload(SalesOrder.lines)
            .joinedload(SalesOrderLine.sku)
            .joinedload(Sku.finished_item),
            joinedload(SalesOrder.lines)
            .joinedload(SalesOrderLine.sku)
            .joinedload(Sku.recipe),
        )
        .where(SalesOrder.id == order_id)
    )
    if not order:
        raise ValueError(f"Unknown order_id={order_id}")
    if order.status not in {"SUBMITTED", "HOLD", "PARTIAL"}:
        raise ValueError(f"Order {order.order_no} in status '{order.status}' cannot be modified")

    decision_map = {d.line_id: d for d in line_decisions}

    # Release any prior reservation if re-deciding a PARTIAL order
    for line in order.lines:
        if Decimal(line.approved_qty) > Decimal("0"):
            bal = lock_or_create_balance(db, line.sku.finished_item_id)
            bal.qty_reserved = max(
                Decimal("0.0000"),
                (Decimal(bal.qty_reserved) - Decimal(line.approved_qty)).quantize(QTY_QUANT),
            )
            line.approved_qty = Decimal("0.0000")
            line.backorder_qty = Decimal("0.0000")

    # Apply optional price overrides (mandatory reason)
    for line in order.lines:
        dec = decision_map.get(line.id)
        if dec and dec.unit_price_override is not None:
            if not dec.price_override_reason.strip():
                raise ValueError("price_override_reason is required when overriding unit_price")
            old_price = format(line.unit_price, "f")
            line.unit_price = Decimal(dec.unit_price_override).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            line.price_override_reason = dec.price_override_reason.strip()
            log_audit(
                db,
                table_name="sales_order_lines",
                record_id=line.id,
                action="PRICE_OVERRIDE",
                user_id=admin_user_id,
                before={"unit_price": old_price},
                after={
                    "unit_price": format(line.unit_price, "f"),
                    "reason": line.price_override_reason,
                },
            )

    order.credit_warning = _check_credit_warning(db, order)

    if action == "HOLD":
        order.status = "HOLD"
        db.flush()
        return order

    if action == "REJECT":
        order.status = "REJECTED"
        order.approved_by = admin_user_id
        order.approved_at = datetime.now(timezone.utc)
        db.flush()
        return order

    if action not in {"APPROVE", "PARTIAL"}:
        raise ValueError("action must be APPROVE, PARTIAL, HOLD, or REJECT")

    all_full = True
    for line in order.lines:
        bal = lock_or_create_balance(db, line.sku.finished_item_id)
        available = (Decimal(bal.qty_on_hand) - Decimal(bal.qty_reserved)).quantize(QTY_QUANT)
        ordered = Decimal(line.ordered_qty)
        dec = decision_map.get(line.id)

        if action == "APPROVE":
            target = ordered
        else:
            requested = (
                Decimal(dec.approved_qty).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
                if dec and dec.approved_qty is not None
                else min(ordered, max(Decimal("0.0000"), available))
            )
            if requested < Decimal("0") or requested > ordered:
                raise ValueError("Partial approved_qty must be between 0 and ordered_qty")
            target = requested

        if target > available:
            raise InsufficientStockError(
                item_name=line.sku.finished_item.name,
                required=target,
                available=max(Decimal("0.0000"), available),
            )

        bal.qty_reserved = (Decimal(bal.qty_reserved) + target).quantize(QTY_QUANT)
        line.approved_qty = target
        line.backorder_qty = (ordered - target).quantize(QTY_QUANT)
        if line.backorder_qty > Decimal("0"):
            all_full = False

    order.status = "APPROVED" if all_full else "PARTIAL"
    order.approved_by = admin_user_id
    order.approved_at = datetime.now(timezone.utc)
    db.flush()
    return order
