"""
Unit-of-Measure conversion service.

Why this is designed this way:
All stock movements are stored in each item's base UoM (`kg`, `l`, `pcs`, `pkt`).
Conversions happen strictly at entry and display through this single service using
`Decimal` arithmetic, preferring item-specific rules (e.g. `1 ctn = 20 pkt` for
Murukku 200 g) over global rules (`1 kg = 1000 g`), and rejecting cross-dimension
nonsense such as `kg -> pcs`.
"""

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.masters import Uom, UomConversion

QTY_QUANT = Decimal("0.0001")


class UomConversionError(ValueError):
    """Raised when a unit conversion is undefined or dimensionally invalid."""


def _find_factor(
    db: Session,
    from_uom_id: int,
    to_uom_id: int,
    item_id: int | None,
) -> Decimal | None:
    direct = db.scalar(
        select(UomConversion).where(
            UomConversion.from_uom_id == from_uom_id,
            UomConversion.to_uom_id == to_uom_id,
            UomConversion.item_id == item_id if item_id is not None else UomConversion.item_id.is_(None),
        )
    )
    if direct:
        return Decimal(direct.factor)

    inverse = db.scalar(
        select(UomConversion).where(
            UomConversion.from_uom_id == to_uom_id,
            UomConversion.to_uom_id == from_uom_id,
            UomConversion.item_id == item_id if item_id is not None else UomConversion.item_id.is_(None),
        )
    )
    if inverse:
        if Decimal(inverse.factor) == Decimal("0"):
            raise UomConversionError("Conversion factor cannot be zero")
        return Decimal("1") / Decimal(inverse.factor)

    return None


def convert_qty(
    db: Session,
    qty: Decimal,
    from_uom_id: int,
    to_uom_id: int,
    item_id: int | None = None,
) -> Decimal:
    qty_dec = Decimal(qty)
    if from_uom_id == to_uom_id:
        return qty_dec.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)

    from_uom = db.get(Uom, from_uom_id)
    to_uom = db.get(Uom, to_uom_id)
    if not from_uom or not to_uom:
        raise UomConversionError("Unknown UoM ID")

    # 1. Item-specific conversion takes precedence (even if item-specific count packs)
    factor: Decimal | None = None
    if item_id is not None:
        factor = _find_factor(db, from_uom_id, to_uom_id, item_id)

    # 2. Global conversion (must share physical dimension/category)
    if factor is None:
        if from_uom.category != to_uom.category:
            raise UomConversionError(
                f"Cannot convert between incompatible UoM categories: {from_uom.code} ({from_uom.category}) -> {to_uom.code} ({to_uom.category})"
            )
        factor = _find_factor(db, from_uom_id, to_uom_id, None)

    if factor is None:
        raise UomConversionError(
            f"No conversion rule defined from '{from_uom.code}' to '{to_uom.code}'"
            + (f" for item {item_id}" if item_id is not None else "")
        )

    return (qty_dec * factor).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def convert_qty_by_code(
    db: Session,
    qty: Decimal,
    from_code: str,
    to_code: str,
    item_id: int | None = None,
) -> Decimal:
    from_uom = db.scalar(select(Uom).where(Uom.code == from_code))
    to_uom = db.scalar(select(Uom).where(Uom.code == to_code))
    if not from_uom or not to_uom:
        raise UomConversionError(f"Unknown UoM code(s): {from_code} -> {to_code}")
    return convert_qty(db, qty, from_uom.id, to_uom.id, item_id=item_id)
