"""
Master data ORM models: UoMs, items, recipes, SKUs (pack sizes), parties, and pricing.

Why this is designed this way:
1. Single `items` table (`RAW`, `PACKING`, `FINISHED`) allows one unified `stock_movements`
   ledger across flour, pouches, cartons, and finished Murukku packets.
2. Splitting `recipes` (bulk dough formulation in kg) from `skus` (pack size, pouch/carton
   packaging BOM, and selling price) makes adding a new pack size (e.g., 500 g) a pure
   data row without duplicating the recipe.
"""

from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Uom(Base):
    __tablename__ = "uoms"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)  # MASS | VOLUME | COUNT


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    item_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # RAW | PACKING | FINISHED
    base_uom_id: Mapped[int] = mapped_column(ForeignKey("uoms.id"), nullable=False, index=True)
    hsn_code: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    tolerance_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("3.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    base_uom: Mapped[Uom] = relationship()


class UomConversion(Base):
    __tablename__ = "uom_conversions"
    __table_args__ = (
        UniqueConstraint("from_uom_id", "to_uom_id", "item_id", name="uq_uom_conv_pair_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    from_uom_id: Mapped[int] = mapped_column(ForeignKey("uoms.id"), nullable=False, index=True)
    to_uom_id: Mapped[int] = mapped_column(ForeignKey("uoms.id"), nullable=False, index=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True, index=True)
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)

    from_uom: Mapped[Uom] = relationship(foreign_keys=[from_uom_id])
    to_uom: Mapped[Uom] = relationship(foreign_keys=[to_uom_id])
    item: Mapped[Item | None] = relationship()


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    output_qty_kg: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    lines: Mapped[list["RecipeLine"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeLine.id",
    )


class RecipeLine(Base):
    __tablename__ = "recipe_lines"
    __table_args__ = (UniqueConstraint("recipe_id", "item_id", name="uq_recipe_line_item"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    qty_per_batch: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)

    recipe: Mapped[Recipe] = relationship(back_populates="lines")
    item: Mapped[Item] = relationship()


class Sku(Base):
    __tablename__ = "skus"

    id: Mapped[int] = mapped_column(primary_key=True)
    finished_item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id"), unique=True, nullable=False, index=True
    )
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False, index=True)
    pack_size_g: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    pouch_item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    carton_item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), nullable=False, index=True)
    packets_per_carton: Mapped[int] = mapped_column(Integer, nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)

    finished_item: Mapped[Item] = relationship(foreign_keys=[finished_item_id])
    recipe: Mapped[Recipe] = relationship()
    pouch_item: Mapped[Item] = relationship(foreign_keys=[pouch_item_id])
    carton_item: Mapped[Item] = relationship(foreign_keys=[carton_item_id])

    @property
    def expected_packets_per_batch(self) -> Decimal:
        from app.services.bom import expected_packets_per_batch

        return expected_packets_per_batch(self.recipe.output_qty_kg, self.pack_size_g)


class Party(Base):
    __tablename__ = "parties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    party_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # CUSTOMER | SUPPLIER
    customer_segment: Mapped[str | None] = mapped_column(String(16), nullable=True)  # RETAILER | DISTRIBUTOR
    gstin: Mapped[str] = mapped_column(String(15), nullable=False, default="")
    state_code: Mapped[str] = mapped_column(String(2), nullable=False)
    state_name: Mapped[str] = mapped_column(String(64), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    salesman_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PriceList(Base):
    __tablename__ = "price_lists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    items: Mapped[list["PriceListItem"]] = relationship(
        back_populates="price_list",
        cascade="all, delete-orphan",
    )


class PriceListItem(Base):
    __tablename__ = "price_list_items"
    __table_args__ = (UniqueConstraint("price_list_id", "sku_id", name="uq_price_list_sku"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    price_list_id: Mapped[int] = mapped_column(ForeignKey("price_lists.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    price_list: Mapped[PriceList] = relationship(back_populates="items")
    sku: Mapped[Sku] = relationship()


class CustomerPrice(Base):
    __tablename__ = "customer_prices"
    __table_args__ = (UniqueConstraint("party_id", "sku_id", name="uq_customer_price_party_sku"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    party_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
