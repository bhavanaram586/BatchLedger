from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DecimalStr


class UomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    category: str


class UomConversionCreate(BaseModel):
    from_uom_id: int
    to_uom_id: int
    item_id: int | None = None
    factor: Decimal = Field(gt=Decimal("0"))


class UomConversionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_uom_id: int
    to_uom_id: int
    item_id: int | None
    factor: DecimalStr
    from_uom: UomOut
    to_uom: UomOut


class UomConvertRequest(BaseModel):
    qty: Decimal
    from_code: str
    to_code: str
    item_id: int | None = None


class UomConvertResponse(BaseModel):
    qty: DecimalStr
    from_code: str
    to_code: str
    converted_qty: DecimalStr


class ItemCreate(BaseModel):
    sku_code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    item_type: str
    base_uom_id: int
    hsn_code: str = ""
    gst_rate: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    reorder_level: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    tolerance_pct: Decimal = Field(default=Decimal("3.00"), ge=Decimal("0"))

    @field_validator("item_type")
    @classmethod
    def validate_item_type(cls, v: str) -> str:
        allowed = {"RAW", "PACKING", "FINISHED"}
        if v not in allowed:
            raise ValueError(f"item_type must be one of {sorted(allowed)}")
        return v


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_code: str
    name: str
    item_type: str
    base_uom_id: int
    hsn_code: str
    gst_rate: DecimalStr
    reorder_level: DecimalStr
    tolerance_pct: DecimalStr
    is_active: bool
    base_uom: UomOut


class RecipeLineCreate(BaseModel):
    item_id: int
    qty_per_batch: Decimal = Field(gt=Decimal("0"))


class RecipeLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    qty_per_batch: DecimalStr
    item: ItemOut


class RecipeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    output_qty_kg: Decimal = Field(gt=Decimal("0"))
    notes: str = ""
    lines: list[RecipeLineCreate] = Field(min_length=1)


class RecipeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    output_qty_kg: DecimalStr
    notes: str
    lines: list[RecipeLineOut]


class SkuCreate(BaseModel):
    finished_item_id: int
    recipe_id: int
    pack_size_g: Decimal = Field(gt=Decimal("0"))
    pouch_item_id: int
    carton_item_id: int
    packets_per_carton: int = Field(gt=0)
    selling_price: Decimal = Field(gt=Decimal("0"))
    shelf_life_days: int = Field(default=90, gt=0)


class SkuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finished_item_id: int
    recipe_id: int
    pack_size_g: DecimalStr
    pouch_item_id: int
    carton_item_id: int
    packets_per_carton: int
    selling_price: DecimalStr
    shelf_life_days: int
    expected_packets_per_batch: DecimalStr
    finished_item: ItemOut
    recipe: RecipeOut
    pouch_item: ItemOut
    carton_item: ItemOut


class PartyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    party_type: str
    customer_segment: str | None = None
    gstin: str = ""
    state_code: str = Field(min_length=2, max_length=2)
    state_name: str = Field(min_length=1, max_length=64)
    address: str = ""
    phone: str = ""
    credit_limit: Decimal | None = Field(default=None, ge=Decimal("0"))
    salesman_id: int | None = None

    @field_validator("party_type")
    @classmethod
    def validate_party_type(cls, v: str) -> str:
        if v not in {"CUSTOMER", "SUPPLIER"}:
            raise ValueError("party_type must be CUSTOMER or SUPPLIER")
        return v


class PartyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    party_type: str
    customer_segment: str | None
    gstin: str
    state_code: str
    state_name: str
    address: str
    phone: str
    credit_limit: DecimalStr | None
    salesman_id: int | None
    is_active: bool


class CustomerPriceUpsert(BaseModel):
    party_id: int
    sku_id: int
    unit_price: Decimal = Field(gt=Decimal("0"))


class CustomerPriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    party_id: int
    sku_id: int
    unit_price: DecimalStr


class PriceListItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    unit_price: DecimalStr


class PriceListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_default: bool
    is_active: bool
    items: list[PriceListItemOut]
