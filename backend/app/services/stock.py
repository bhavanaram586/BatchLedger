"""
Stock Movement Ledger and Moving Weighted Average service.

Why this is designed this way:
Every inventory change passes through `record_movement` inside a single DB transaction.
`stock_balances` is row-locked (`SELECT ... FOR UPDATE`), negative stock is strictly
rejected with an exact shortage quantity, and moving weighted average (`avg_unit_cost`)
is kept at 6 decimal places (e.g., ₹43.125000/kg) so subsequent issues do not drift.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.masters import Item
from app.models.stock import StockBalance, StockMovement

QTY_QUANT = Decimal("0.0001")
COST_QUANT = Decimal("0.000001")
MONEY_QUANT = Decimal("0.01")


class InsufficientStockError(ValueError):
    def __init__(self, item_name: str, required: Decimal, available: Decimal) -> None:
        self.item_name = item_name
        self.required = required
        self.available = available
        self.shortage = (required - available).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        super().__init__(
            f"Insufficient stock for '{item_name}': need {self.required}, "
            f"on hand {self.available}, short by {self.shortage}"
        )


@dataclass(frozen=True)
class LedgerLineView:
    movement: StockMovement
    running_balance: Decimal


def lock_or_create_balance(db: Session, item_id: int) -> StockBalance:
    balance = db.scalar(
        select(StockBalance).where(StockBalance.item_id == item_id).with_for_update()
    )
    if not balance:
        balance = StockBalance(
            item_id=item_id,
            qty_on_hand=Decimal("0.0000"),
            qty_reserved=Decimal("0.0000"),
            avg_unit_cost=Decimal("0.000000"),
            total_value=Decimal("0.00"),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(balance)
        db.flush()
    return balance


def record_movement(
    db: Session,
    *,
    item_id: int,
    qty_delta: Decimal,
    movement_type: str,
    source_doc_type: str,
    source_doc_id: int,
    user_id: int,
    unit_cost: Decimal | None = None,
    total_value_override: Decimal | None = None,
    batch_no: str | None = None,
    notes: str = "",
) -> StockMovement:
    qty_dec = Decimal(qty_delta).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    if qty_dec == Decimal("0.0000"):
        raise ValueError("Movement quantity cannot be zero")

    item = db.get(Item, item_id)
    if not item:
        raise ValueError(f"Unknown item_id={item_id}")

    balance = lock_or_create_balance(db, item_id)
    old_qty = Decimal(balance.qty_on_hand)
    old_value = Decimal(balance.total_value)

    if qty_dec > Decimal("0"):
        if unit_cost is None:
            if old_qty > Decimal("0"):
                eff_cost = Decimal(balance.avg_unit_cost)
            else:
                raise ValueError(f"unit_cost is required for incoming movement on '{item.name}'")
        else:
            eff_cost = Decimal(unit_cost).quantize(COST_QUANT, rounding=ROUND_HALF_UP)
            if eff_cost < Decimal("0"):
                raise ValueError("unit_cost cannot be negative")

        if total_value_override is not None:
            signed_value = Decimal(total_value_override).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        else:
            signed_value = (qty_dec * eff_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

        new_qty = (old_qty + qty_dec).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        new_value = (old_value + signed_value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        new_avg = (new_value / new_qty).quantize(COST_QUANT, rounding=ROUND_HALF_UP)

        balance.qty_on_hand = new_qty
        balance.total_value = new_value
        balance.avg_unit_cost = new_avg
    else:
        required = abs(qty_dec)
        new_qty = (old_qty + qty_dec).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        if new_qty < Decimal("0.0000"):
            raise InsufficientStockError(item_name=item.name, required=required, available=old_qty)

        eff_cost = (
            Decimal(unit_cost).quantize(COST_QUANT, rounding=ROUND_HALF_UP)
            if unit_cost is not None
            else Decimal(balance.avg_unit_cost)
        )
        out_value_abs = (required * eff_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        signed_value = -out_value_abs

        balance.qty_on_hand = new_qty
        if new_qty == Decimal("0.0000"):
            balance.total_value = Decimal("0.00")
            balance.avg_unit_cost = Decimal("0.000000")
        else:
            new_value = max(Decimal("0.00"), (old_value + signed_value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))
            balance.total_value = new_value
            balance.avg_unit_cost = (new_value / new_qty).quantize(COST_QUANT, rounding=ROUND_HALF_UP)

    balance.updated_at = datetime.now(timezone.utc)

    movement = StockMovement(
        item_id=item_id,
        batch_no=batch_no,
        qty=qty_dec,
        unit_cost=eff_cost,
        value=signed_value,
        movement_type=movement_type,
        source_doc_type=source_doc_type,
        source_doc_id=source_doc_id,
        notes=notes,
        user_id=user_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(movement)
    db.flush()
    return movement


def get_item_ledger(db: Session, item_id: int) -> list[LedgerLineView]:
    movements = list(
        db.scalars(
            select(StockMovement)
            .where(StockMovement.item_id == item_id)
            .order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
        ).all()
    )
    running = Decimal("0.0000")
    views: list[LedgerLineView] = []
    for mov in movements:
        running = (running + Decimal(mov.qty)).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        views.append(LedgerLineView(movement=mov, running_balance=running))
    return views


def reconcile_stock_ledger(db: Session) -> dict:
    ledger_sums = dict(
        db.execute(
            select(StockMovement.item_id, func.coalesce(func.sum(StockMovement.qty), 0))
            .group_by(StockMovement.item_id)
        ).all()
    )
    balances = {
        b.item_id: Decimal(b.qty_on_hand).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        for b in db.scalars(select(StockBalance)).all()
    }
    all_item_ids = sorted(set(ledger_sums.keys()) | set(balances.keys()))
    discrepancies = []
    for iid in all_item_ids:
        ledger_qty = Decimal(ledger_sums.get(iid, 0)).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        cached_qty = balances.get(iid, Decimal("0.0000"))
        if ledger_qty != cached_qty:
            discrepancies.append(
                {
                    "item_id": iid,
                    "ledger_qty": format(ledger_qty, "f"),
                    "cached_qty": format(cached_qty, "f"),
                }
            )
    return {
        "ok": len(discrepancies) == 0,
        "checked_items": len(all_item_ids),
        "discrepancies": discrepancies,
    }
