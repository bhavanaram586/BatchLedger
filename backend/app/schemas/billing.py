from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr
from app.schemas.masters import PartyOut


class InvoiceCreateRequest(BaseModel):
    order_id: int
    invoice_date: date


class InvoiceLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    item_name: str
    hsn_code: str
    qty: DecimalStr
    unit_price: DecimalStr
    taxable_value: DecimalStr
    gst_rate: DecimalStr
    cgst: DecimalStr
    sgst: DecimalStr
    igst: DecimalStr
    line_total: DecimalStr


class CreditNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    credit_note_no: str
    fy_label: str
    invoice_id: int
    credit_date: date
    reason: str
    taxable_value: DecimalStr
    cgst: DecimalStr
    sgst: DecimalStr
    igst: DecimalStr
    total_amount: DecimalStr
    restock_fg: bool
    created_at: datetime


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_no: str
    fy_label: str
    order_id: int
    customer_id: int
    invoice_date: date
    seller_gstin: str
    seller_state_code: str
    seller_state_name: str
    buyer_gstin: str
    place_of_supply_code: str
    place_of_supply_name: str
    taxable_value: DecimalStr
    cgst_total: DecimalStr
    sgst_total: DecimalStr
    igst_total: DecimalStr
    grand_total: DecimalStr
    amount_in_words: str
    status: str
    created_at: datetime
    customer: PartyOut
    lines: list[InvoiceLineOut]
    credit_notes: list[CreditNoteOut]
    whatsapp_url: str = ""


class CreditNoteCreateRequest(BaseModel):
    invoice_id: int
    credit_date: date
    reason: str = Field(min_length=3, max_length=255)
    proportion: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("1"))
    restock_fg: bool = False


class DispatchCreateRequest(BaseModel):
    order_id: int
    dispatch_date: date
    vehicle_notes: str = ""


class DispatchLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    batch_id: int
    qty: DecimalStr


class DispatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dispatch_no: str
    order_id: int
    invoice_id: int | None
    dispatch_date: date
    vehicle_notes: str
    created_at: datetime
    lines: list[DispatchLineOut]


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_name: str
    record_id: int
    action: str
    before_json: str | None
    after_json: str | None
    user_id: int
    created_at: datetime
