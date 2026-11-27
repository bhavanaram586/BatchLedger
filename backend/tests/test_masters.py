from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Recipe, Sku, Uom
from app.services.bom import expected_packets_per_batch, planned_packaging, planned_raw_materials, resolve_selling_price


def test_murukku_200g_bom_calculations(db_session) -> None:
    sku = db_session.scalar(
        select(Sku).join(Item, Item.id == Sku.finished_item_id).where(Item.sku_code == "FG-MURUKKU-200G")
    )
    assert sku is not None
    assert expected_packets_per_batch(sku.recipe.output_qty_kg, sku.pack_size_g) == Decimal("200.0000")

    raw_plan = planned_raw_materials(sku.recipe, Decimal("1"))
    by_name = {r.item_name: r.planned_qty for r in raw_plan}
    assert by_name["Rice & Besan Flour"] == Decimal("40.0000")
    assert by_name["Refined Cooking Oil"] == Decimal("10.0000")
    assert by_name["Salt & Spice Mix"] == Decimal("1.2000")

    pkg = planned_packaging(sku, Decimal("188"))
    assert pkg.planned_pouches == Decimal("188.0000")
    assert pkg.planned_cartons == Decimal("9.4000")


def test_adding_500g_pack_shares_same_recipe_as_data_only(db_session) -> None:
    recipe = db_session.scalar(select(Recipe).where(Recipe.code == "REC-MURUKKU"))
    pkt_uom = db_session.scalar(select(Uom).where(Uom.code == "pkt"))
    pcs_uom = db_session.scalar(select(Uom).where(Uom.code == "pcs"))
    carton = db_session.scalar(select(Item).where(Item.sku_code == "PKG-CARTON-20"))
    assert recipe and pkt_uom and pcs_uom and carton

    pouch_500 = Item(
        sku_code="PKG-POUCH-500G",
        name="Murukku 500 g Pouch",
        item_type="PACKING",
        base_uom_id=pcs_uom.id,
        hsn_code="39232100",
        gst_rate=Decimal("18.00"),
    )
    fg_500 = Item(
        sku_code="FG-MURUKKU-500G",
        name="Murukku 500 g",
        item_type="FINISHED",
        base_uom_id=pkt_uom.id,
        hsn_code="21069099",
        gst_rate=Decimal("5.00"),
    )
    db_session.add_all([pouch_500, fg_500])
    db_session.flush()

    sku_500 = Sku(
        finished_item_id=fg_500.id,
        recipe_id=recipe.id,
        pack_size_g=Decimal("500.00"),
        pouch_item_id=pouch_500.id,
        carton_item_id=carton.id,
        packets_per_carton=10,
        selling_price=Decimal("120.00"),
        shelf_life_days=90,
    )
    db_session.add(sku_500)
    db_session.commit()

    assert sku_500.expected_packets_per_batch == Decimal("80.0000")


def test_customer_price_override_and_default_price_list(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a

    assert resolve_selling_price(db_session, sku, retailer_a.id) == Decimal("50.00")

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    resp = client.post(
        "/api/masters/customer-prices",
        json={"party_id": retailer_a.id, "sku_id": sku.id, "unit_price": "48.50"},
    )
    assert resp.status_code == 200
    assert resp.json()["unit_price"] == "48.50"
    assert resolve_selling_price(db_session, sku, retailer_a.id) == Decimal("48.50")


def test_wire_decimals_are_strings_and_salesman_parties_scoped(client: TestClient) -> None:
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    parties_resp = client.get("/api/masters/parties")
    assert parties_resp.status_code == 200
    names = [p["name"] for p in parties_resp.json()]
    assert names == ["Retailer A"]

    skus_resp = client.get("/api/masters/skus")
    assert skus_resp.status_code == 200
    sku_json = skus_resp.json()[0]
    assert isinstance(sku_json["selling_price"], str)
    assert sku_json["selling_price"] == "50.00"
    assert isinstance(sku_json["expected_packets_per_batch"], str)
    assert sku_json["expected_packets_per_batch"] == "200.0000"


def test_auditor_cannot_write_masters(client: TestClient) -> None:
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    resp = client.post(
        "/api/masters/items",
        json={
            "sku_code": "RAW-TEST",
            "name": "Test Flour",
            "item_type": "RAW",
            "base_uom_id": 1,
        },
    )
    assert resp.status_code == 403
