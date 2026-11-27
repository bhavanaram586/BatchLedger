from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr
from app.schemas.masters import PartyOut, SkuOut


class SalesOrderLineCreate(BaseModel):
    sku_id: int
    ordered_qty: Decimal = Field(gt=Decimal("0"))


class SalesOrderCreate(BaseModel):
    client_uuid: str = Field(min_length=8, max_length=64)
    customer_id: int
    order_date: date
    notes: str = ""
    lines: list[SalesOrderLineCreate] = Field(min_length=1)


class LineCoverageOut(BaseModel):
    on_hand: DecimalStr
    reserved: DecimalStr
    available: DecimalStr
    shortage: DecimalStr
    suggested_batches: int
    suggestion_text: str


class SalesOrderLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    ordered_qty: DecimalStr
    approved_qty: DecimalStr
    backorder_qty: DecimalStr
    dispatched_qty: DecimalStr
    unit_price: DecimalStr
    price_override_reason: str
    sku: SkuOut
    coverage: LineCoverageOut | None = None


class SalesOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    client_uuid: str
    customer_id: int
    salesman_id: int
    order_date: date
    status: str
    credit_warning: str
    notes: str
    created_at: datetime
    customer: PartyOut
    lines: list[SalesOrderLineOut]
    idempotent_replay: bool = False


class LineDecisionCreate(BaseModel):
    line_id: int
    approved_qty: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_price_override: Decimal | None = Field(default=None, gt=Decimal("0"))
    price_override_reason: str = ""


class OrderDecisionRequest(BaseModel):
    action: str  # APPROVE | PARTIAL | HOLD | REJECT
    lines: list[LineDecisionCreate] = Field(default_factory=list)


class CustomerSalesSummaryOut(BaseModel):
    customer_id: int
    customer_name: str
    order_count: int
    total_ordered_qty: DecimalStr
    total_ordered_value: DecimalStr
