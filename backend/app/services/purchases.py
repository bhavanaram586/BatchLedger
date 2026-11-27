"""
Purchase / GRN service.

Why this is designed this way:
Converts incoming supplier quantities from purchase UoM into each item's base UoM
via `uom.py` and posts `PURCHASE` stock ledger movements in the same DB transaction,
updating moving weighted average cost immediately.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.masters import Item, Party
from app.models.stock import Purchase, PurchaseLine
from app.services.stock import COST_QUANT, MONEY_QUANT, QTY_QUANT, record_movement
from app.services.uom import convert_qty


@dataclass(frozen=True)
class PurchaseLineInput:
    item_id: int
    qty: Decimal
    uom_id: int
    unit_rate: Decimal  # Rate per unit of `uom_id`


def _next_grn_no(db: Session) -> str:
    count = db.scalar(select(func.count(Purchase.id))) or 0
    return f"GRN-{count + 1:04d}"


def create_purchase_grn(
    db: Session,
    *,
    supplier_id: int,
    purchase_date: date,
    supplier_invoice_no: str,
    notes: str,
    lines: list[PurchaseLineInput],
    user_id: int,
) -> Purchase:
    supplier = db.get(Party, supplier_id)
    if not supplier or supplier.party_type != "SUPPLIER":
        raise ValueError("supplier_id must reference an existing SUPPLIER party")
    if not lines:
        raise ValueError("Purchase must contain at least one line")

    purchase = Purchase(
        grn_no=_next_grn_no(db),
        supplier_id=supplier_id,
        purchase_date=purchase_date,
        supplier_invoice_no=supplier_invoice_no,
        notes=notes,
        created_by=user_id,
    )
    db.add(purchase)
    db.flush()

    for line_in in lines:
        item = db.get(Item, line_in.item_id)
        if not item:
            raise ValueError(f"Unknown item_id={line_in.item_id}")

        qty_dec = Decimal(line_in.qty).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        rate_dec = Decimal(line_in.unit_rate).quantize(COST_QUANT, rounding=ROUND_HALF_UP)
        if qty_dec <= Decimal("0") or rate_dec < Decimal("0"):
            raise ValueError("Purchase qty must be positive and rate non-negative")

        base_qty = convert_qty(
            db,
            qty=qty_dec,
            from_uom_id=line_in.uom_id,
            to_uom_id=item.base_uom_id,
            item_id=item.id,
        )
        line_total = (qty_dec * rate_dec).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        base_unit_rate = (line_total / base_qty).quantize(COST_QUANT, rounding=ROUND_HALF_UP)

        p_line = PurchaseLine(
            purchase_id=purchase.id,
            item_id=item.id,
            qty=qty_dec,
            uom_id=line_in.uom_id,
            base_qty=base_qty,
            unit_rate=base_unit_rate,
            line_total=line_total,
        )
        db.add(p_line)

        record_movement(
            db,
            item_id=item.id,
            qty_delta=base_qty,
            movement_type="PURCHASE",
            source_doc_type="PURCHASE",
            source_doc_id=purchase.id,
            user_id=user_id,
            unit_cost=base_unit_rate,
            total_value_override=line_total,
            notes=f"GRN {purchase.grn_no}",
        )

    db.flush()
    return purchase
