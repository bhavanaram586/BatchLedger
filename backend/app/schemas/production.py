from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr
from app.schemas.masters import ItemOut, SkuOut


class RawIssueCreate(BaseModel):
    item_id: int
    actual_qty: Decimal = Field(gt=Decimal("0"))


class ProductionRunCreate(BaseModel):
    sku_id: int
    batches_count: Decimal = Field(gt=Decimal("0"))
    run_date: date
    raw_issues: list[RawIssueCreate] = Field(min_length=1)
    good_packets: Decimal = Field(gt=Decimal("0"))
    damaged_pouches: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    cartons_used: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    scrap_kg: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str = ""


class ProductionIssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    issue_category: str
    planned_qty: DecimalStr
    actual_qty: DecimalStr
    variance_pct: DecimalStr
    is_flagged: bool
    unit_cost: DecimalStr
    total_cost: DecimalStr
    item: ItemOut


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_no: str
    sku_id: int
    production_run_id: int | None
    mfg_date: date
    expiry_date: date
    qty_produced: DecimalStr
    qty_remaining: DecimalStr


class ProductionOutputOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    good_packets: DecimalStr
    damaged_pouches: DecimalStr
    cartons_used: DecimalStr
    scrap_kg: DecimalStr
    batch: BatchOut


class ProductionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_no: str
    sku_id: int
    batches_count: DecimalStr
    run_date: date
    status: str
    expected_packets: DecimalStr
    good_packets: DecimalStr
    yield_variance_pct: DecimalStr
    yield_flagged: bool
    material_cost: DecimalStr
    packaging_cost: DecimalStr
    overhead_cost: DecimalStr
    total_cost: DecimalStr
    cost_per_packet: DecimalStr
    fifo_cost_per_packet: DecimalStr | None
    notes: str
    created_at: datetime
    sku: SkuOut
    issues: list[ProductionIssueOut]
    output: ProductionOutputOut | None
