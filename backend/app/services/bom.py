"""
Recipe, Pack-Size SKU BOM, and Price Resolution service.

Why this is designed this way:
Separates dough formulation (`Recipe`) from finished pack size (`Sku`). Expected packets
per batch are derived mathematically (`recipe.output_qty_kg * 1000 / sku.pack_size_g`)
rather than hardcoded, so adding a 500 g pack on the same recipe automatically yields
80 packets/batch with its own pouch and carton requirements.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.masters import CustomerPrice, PriceList, PriceListItem, Recipe, Sku

QTY_QUANT = Decimal("0.0001")
MONEY_QUANT = Decimal("0.01")


@dataclass(frozen=True)
class PlannedMaterial:
    item_id: int
    item_name: str
    uom_code: str
    planned_qty: Decimal


@dataclass(frozen=True)
class PlannedPackaging:
    pouch_item_id: int
    carton_item_id: int
    planned_pouches: Decimal
    planned_cartons: Decimal


def expected_packets_per_batch(output_qty_kg: Decimal, pack_size_g: Decimal) -> Decimal:
    if pack_size_g <= Decimal("0"):
        raise ValueError("Pack size in grams must be positive")
    return ((Decimal(output_qty_kg) * Decimal("1000")) / Decimal(pack_size_g)).quantize(
        QTY_QUANT, rounding=ROUND_HALF_UP
    )


def planned_raw_materials(recipe: Recipe, batches: Decimal) -> list[PlannedMaterial]:
    batches_dec = Decimal(batches)
    result: list[PlannedMaterial] = []
    for line in recipe.lines:
        planned = (Decimal(line.qty_per_batch) * batches_dec).quantize(
            QTY_QUANT, rounding=ROUND_HALF_UP
        )
        result.append(
            PlannedMaterial(
                item_id=line.item_id,
                item_name=line.item.name,
                uom_code=line.item.base_uom.code,
                planned_qty=planned,
            )
        )
    return result


def planned_packaging(sku: Sku, good_packets: Decimal) -> PlannedPackaging:
    good_dec = Decimal(good_packets)
    if sku.packets_per_carton <= 0:
        raise ValueError("packets_per_carton must be positive")
    cartons = (good_dec / Decimal(sku.packets_per_carton)).quantize(
        QTY_QUANT, rounding=ROUND_HALF_UP
    )
    return PlannedPackaging(
        pouch_item_id=sku.pouch_item_id,
        carton_item_id=sku.carton_item_id,
        planned_pouches=good_dec.quantize(QTY_QUANT, rounding=ROUND_HALF_UP),
        planned_cartons=cartons,
    )


def resolve_selling_price(db: Session, sku: Sku, customer_id: int | None = None) -> Decimal:
    if customer_id is not None:
        cust_price = db.scalar(
            select(CustomerPrice).where(
                CustomerPrice.party_id == customer_id,
                CustomerPrice.sku_id == sku.id,
            )
        )
        if cust_price:
            return Decimal(cust_price.unit_price).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    default_list_item = db.scalar(
        select(PriceListItem)
        .join(PriceList, PriceList.id == PriceListItem.price_list_id)
        .where(
            PriceList.is_default.is_(True),
            PriceList.is_active.is_(True),
            PriceListItem.sku_id == sku.id,
        )
    )
    if default_list_item:
        return Decimal(default_list_item.unit_price).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    return Decimal(sku.selling_price).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
