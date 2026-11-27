"""Masters tables: UoMs, conversions, items, recipes, SKUs, parties, price lists

Revision ID: 0002_masters_and_uoms
Revises: 0001_initial_auth
Create Date: 2026-11-27 13:30:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_masters_and_uoms"
down_revision: Union[str, None] = "0001_initial_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "uoms",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uoms")),
    )
    op.create_index(op.f("ix_uoms_code"), "uoms", ["code"], unique=True)

    op.create_table(
        "items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sku_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("item_type", sa.String(length=16), nullable=False),
        sa.Column("base_uom_id", sa.Integer(), nullable=False),
        sa.Column("hsn_code", sa.String(length=16), nullable=False),
        sa.Column("gst_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("reorder_level", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("tolerance_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["base_uom_id"], ["uoms.id"], name=op.f("fk_items_base_uom_id_uoms")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_items")),
    )
    op.create_index(op.f("ix_items_base_uom_id"), "items", ["base_uom_id"], unique=False)
    op.create_index(op.f("ix_items_item_type"), "items", ["item_type"], unique=True if False else False)
    op.create_index(op.f("ix_items_sku_code"), "items", ["sku_code"], unique=True)

    op.create_table(
        "uom_conversions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("from_uom_id", sa.Integer(), nullable=False),
        sa.Column("to_uom_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("factor", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.ForeignKeyConstraint(["from_uom_id"], ["uoms.id"], name=op.f("fk_uom_conversions_from_uom_id_uoms")),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_uom_conversions_item_id_items")),
        sa.ForeignKeyConstraint(["to_uom_id"], ["uoms.id"], name=op.f("fk_uom_conversions_to_uom_id_uoms")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uom_conversions")),
        sa.UniqueConstraint("from_uom_id", "to_uom_id", "item_id", name="uq_uom_conv_pair_item"),
    )
    op.create_index(op.f("ix_uom_conversions_from_uom_id"), "uom_conversions", ["from_uom_id"], unique=False)
    op.create_index(op.f("ix_uom_conversions_item_id"), "uom_conversions", ["item_id"], unique=False)
    op.create_index(op.f("ix_uom_conversions_to_uom_id"), "uom_conversions", ["to_uom_id"], unique=False)

    op.create_table(
        "recipes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("output_qty_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipes")),
    )
    op.create_index(op.f("ix_recipes_code"), "recipes", ["code"], unique=True)

    op.create_table(
        "recipe_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("qty_per_batch", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_recipe_lines_item_id_items")),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], name=op.f("fk_recipe_lines_recipe_id_recipes")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipe_lines")),
        sa.UniqueConstraint("recipe_id", "item_id", name="uq_recipe_line_item"),
    )
    op.create_index(op.f("ix_recipe_lines_item_id"), "recipe_lines", ["item_id"], unique=False)
    op.create_index(op.f("ix_recipe_lines_recipe_id"), "recipe_lines", ["recipe_id"], unique=False)

    op.create_table(
        "skus",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("finished_item_id", sa.Integer(), nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("pack_size_g", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("pouch_item_id", sa.Integer(), nullable=False),
        sa.Column("carton_item_id", sa.Integer(), nullable=False),
        sa.Column("packets_per_carton", sa.Integer(), nullable=False),
        sa.Column("selling_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("shelf_life_days", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["carton_item_id"], ["items.id"], name=op.f("fk_skus_carton_item_id_items")),
        sa.ForeignKeyConstraint(["finished_item_id"], ["items.id"], name=op.f("fk_skus_finished_item_id_items")),
        sa.ForeignKeyConstraint(["pouch_item_id"], ["items.id"], name=op.f("fk_skus_pouch_item_id_items")),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], name=op.f("fk_skus_recipe_id_recipes")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skus")),
    )
    op.create_index(op.f("ix_skus_carton_item_id"), "skus", ["carton_item_id"], unique=False)
    op.create_index(op.f("ix_skus_finished_item_id"), "skus", ["finished_item_id"], unique=True)
    op.create_index(op.f("ix_skus_pouch_item_id"), "skus", ["pouch_item_id"], unique=False)
    op.create_index(op.f("ix_skus_recipe_id"), "skus", ["recipe_id"], unique=False)

    op.create_table(
        "parties",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("party_type", sa.String(length=16), nullable=False),
        sa.Column("customer_segment", sa.String(length=16), nullable=True),
        sa.Column("gstin", sa.String(length=15), nullable=False),
        sa.Column("state_code", sa.String(length=2), nullable=False),
        sa.Column("state_name", sa.String(length=64), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("phone", sa.String(length=24), nullable=False),
        sa.Column("credit_limit", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("salesman_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["salesman_id"], ["users.id"], name=op.f("fk_parties_salesman_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parties")),
    )
    op.create_index(op.f("ix_parties_name"), "parties", ["name"], unique=False)
    op.create_index(op.f("ix_parties_party_type"), "parties", ["party_type"], unique=False)
    op.create_index(op.f("ix_parties_salesman_id"), "parties", ["salesman_id"], unique=False)

    op.create_table(
        "price_lists",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_lists")),
        sa.UniqueConstraint("name", name=op.f("uq_price_lists_name")),
    )

    op.create_table(
        "price_list_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("price_list_id", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["price_list_id"], ["price_lists.id"], name=op.f("fk_price_list_items_price_list_id_price_lists")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_price_list_items_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_list_items")),
        sa.UniqueConstraint("price_list_id", "sku_id", name="uq_price_list_sku"),
    )
    op.create_index(op.f("ix_price_list_items_price_list_id"), "price_list_items", ["price_list_id"], unique=False)
    op.create_index(op.f("ix_price_list_items_sku_id"), "price_list_items", ["sku_id"], unique=False)

    op.create_table(
        "customer_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("party_id", sa.Integer(), nullable=False),
        sa.Column("sku_id", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["party_id"], ["parties.id"], name=op.f("fk_customer_prices_party_id_parties")),
        sa.ForeignKeyConstraint(["sku_id"], ["skus.id"], name=op.f("fk_customer_prices_sku_id_skus")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_prices")),
        sa.UniqueConstraint("party_id", "sku_id", name="uq_customer_price_party_sku"),
    )
    op.create_index(op.f("ix_customer_prices_party_id"), "customer_prices", ["party_id"], unique=False)
    op.create_index(op.f("ix_customer_prices_sku_id"), "customer_prices", ["sku_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_customer_prices_sku_id"), table_name="customer_prices")
    op.drop_index(op.f("ix_customer_prices_party_id"), table_name="customer_prices")
    op.drop_table("customer_prices")
    op.drop_index(op.f("ix_price_list_items_sku_id"), table_name="price_list_items")
    op.drop_index(op.f("ix_price_list_items_price_list_id"), table_name="price_list_items")
    op.drop_table("price_list_items")
    op.drop_table("price_lists")
    op.drop_index(op.f("ix_parties_salesman_id"), table_name="parties")
    op.drop_index(op.f("ix_parties_party_type"), table_name="parties")
    op.drop_index(op.f("ix_parties_name"), table_name="parties")
    op.drop_table("parties")
    op.drop_index(op.f("ix_skus_recipe_id"), table_name="skus")
    op.drop_index(op.f("ix_skus_pouch_item_id"), table_name="skus")
    op.drop_index(op.f("ix_skus_finished_item_id"), table_name="skus")
    op.drop_index(op.f("ix_skus_carton_item_id"), table_name="skus")
    op.drop_table("skus")
    op.drop_index(op.f("ix_recipe_lines_recipe_id"), table_name="recipe_lines")
    op.drop_index(op.f("ix_recipe_lines_item_id"), table_name="recipe_lines")
    op.drop_table("recipe_lines")
    op.drop_index(op.f("ix_recipes_code"), table_name="recipes")
    op.drop_table("recipes")
    op.drop_index(op.f("ix_uom_conversions_to_uom_id"), table_name="uom_conversions")
    op.drop_index(op.f("ix_uom_conversions_item_id"), table_name="uom_conversions")
    op.drop_index(op.f("ix_uom_conversions_from_uom_id"), table_name="uom_conversions")
    op.drop_table("uom_conversions")
    op.drop_index(op.f("ix_items_sku_code"), table_name="items")
    op.drop_index(op.f("ix_items_item_type"), table_name="items")
    op.drop_index(op.f("ix_items_base_uom_id"), table_name="items")
    op.drop_table("items")
    op.drop_index(op.f("ix_uoms_code"), table_name="uoms")
    op.drop_table("uoms")
