from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DecimalStr
from app.schemas.masters import PartyOut


class AllocationCreate(BaseModel):
    invoice_id: int
    allocated_amount: Decimal = Field(gt=Decimal("0"))


class PaymentCreate(BaseModel):
    customer_id: int
    payment_date: date
    amount: Decimal = Field(gt=Decimal("0"))
    mode: str = "UPI"
    reference: str = ""
    notes: str = ""
    allocations: list[AllocationCreate] = Field(default_factory=list)


class PaymentAllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    allocated_amount: DecimalStr


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_no: str
    customer_id: int
    payment_date: date
    amount: DecimalStr
    mode: str
    reference: str
    notes: str
    created_at: datetime
    customer: PartyOut
    allocations: list[PaymentAllocationOut]


class CustomerAgeingOut(BaseModel):
    customer_id: int
    customer_name: str
    total_invoiced: DecimalStr
    total_credited: DecimalStr
    total_paid: DecimalStr
    total_outstanding: DecimalStr
    bucket_0_30: DecimalStr
    bucket_31_60: DecimalStr
    bucket_61_90: DecimalStr
    bucket_90_plus: DecimalStr
