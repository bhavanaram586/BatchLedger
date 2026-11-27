from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr


class OverheadCreate(BaseModel):
    production_run_id: int | None = None
    month_key: str = Field(min_length=7, max_length=7)
    category: str
    amount: Decimal = Field(gt=Decimal("0"))
    notes: str = ""


class OverheadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    production_run_id: int | None
    month_key: str
    category: str
    amount: DecimalStr
    notes: str
    created_at: datetime


class RunCostSummaryOut(BaseModel):
    run_id: int
    run_no: str
    run_date: str
    sku_name: str
    good_packets: DecimalStr
    output_kg: DecimalStr
    material_cost: DecimalStr
    packaging_cost: DecimalStr
    direct_overhead: DecimalStr
    allocated_monthly_overhead: DecimalStr
    total_overhead: DecimalStr
    wa_run_total: DecimalStr
    wa_cost_per_packet: DecimalStr
    selling_price: DecimalStr
    margin_per_packet: DecimalStr
    margin_pct: DecimalStr
    fifo_mat_pkg_cost: DecimalStr
    fifo_run_total: DecimalStr
    fifo_cost_per_packet: DecimalStr
    books_method_note: str
