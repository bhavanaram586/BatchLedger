from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr
from app.schemas.masters import ItemOut, PartyOut, UomOut


class StockBalanceOut(BaseModel):
    item_id: int
    sku_code: str
    item_name: str
    item_type: str
    base_uom_code: str
    qty_on_hand: DecimalStr
    qty_reserved: DecimalStr
    qty_available: DecimalStr
    avg_unit_cost: DecimalStr
    total_value: DecimalStr
    reorder_level: DecimalStr
    is_low_stock: bool


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    batch_no: str | None
    qty: DecimalStr
    unit_cost: DecimalStr
    value: DecimalStr
    movement_type: str
    source_doc_type: str
    source_doc_id: int
    notes: str
    user_id: int
    created_at: datetime
    running_balance: DecimalStr


class StockAdjustRequest(BaseModel):
    item_id: int
    qty_delta: Decimal
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    reason: str = Field(min_length=3, max_length=255)


class PurchaseLineCreate(BaseModel):
    item_id: int
    qty: Decimal = Field(gt=Decimal("0"))
    uom_id: int
    unit_rate: Decimal = Field(ge=Decimal("0"))


class PurchaseCreate(BaseModel):
    supplier_id: int
    purchase_date: date
    supplier_invoice_no: str = ""
    notes: str = ""
    lines: list[PurchaseLineCreate] = Field(min_length=1)


class PurchaseLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    qty: DecimalStr
    uom_id: int
    base_qty: DecimalStr
    unit_rate: DecimalStr
    line_total: DecimalStr
    item: ItemOut
    uom: UomOut


class PurchaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    grn_no: str
    supplier_id: int
    purchase_date: date
    supplier_invoice_no: str
    notes: str
    created_by: int
    created_at: datetime
    supplier: PartyOut
    lines: list[PurchaseLineOut]
