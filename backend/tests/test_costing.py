from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Recipe, Sku, Uom
from app.services.stock import record_movement


def test_benchmark_costing_weighted_average_and_fifo_comparison(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and sku

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})

    # Purchase 60 kg flour @ 45 (avg becomes 43.125)
    client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": "2026-11-27",
            "lines": [{"item_id": flour.id, "qty": "60", "uom_id": kg.id, "unit_rate": "45"}],
        },
    )

    # Run 1 batch: 40 kg flour, 10.5 l oil, 1.2 kg spice; 188 good, 6 damaged, 9 cartons
    run = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku.id,
            "batches_count": "1",
            "run_date": "2026-11-27",
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10.5"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "188",
            "damaged_pouches": "6",
            "cartons_used": "9",
        },
    ).json()

    # Step 8: Labour 1200 + Gas/power 600 for the run
    assert (
        client.post(
            "/api/costing/overheads",
            json={
                "production_run_id": run["id"],
                "month_key": "2026-11",
                "category": "LABOUR",
                "amount": "1200.00",
                "notes": "Frying + packing labour",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/costing/overheads",
            json={
                "production_run_id": run["id"],
                "month_key": "2026-11",
                "category": "GAS_POWER",
                "amount": "600.00",
                "notes": "LPG + electricity",
            },
        ).status_code
        == 201
    )

    cost_rows = client.get("/api/costing/runs").json()
    assert len(cost_rows) == 1
    c = cost_rows[0]
    assert c["wa_run_total"] == "5855.00"
    assert c["wa_cost_per_packet"] == "31.14"
    assert c["selling_price"] == "50.00"
    assert c["margin_per_packet"] == "18.86"
    assert c["margin_pct"] == "37.7"

    # FIFO comparison: 40*42=1680 -> run total 5810 -> 30.90/pkt
    assert c["fifo_run_total"] == "5810.00"
    assert c["fifo_cost_per_packet"] == "30.90"
    assert "Weighted average is the books method" in c["books_method_note"]


def test_monthly_overhead_allocated_by_kg_of_output(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    pouch_200 = db_session.scalar(select(Item).where(Item.sku_code == "PKG-POUCH-200G"))
    carton = db_session.scalar(select(Item).where(Item.sku_code == "PKG-CARTON-20"))
    recipe = db_session.scalar(select(Recipe).where(Recipe.code == "REC-MURUKKU"))
    pkt_uom = db_session.scalar(select(Uom).where(Uom.code == "pkt"))
    sku_200 = db_session.scalar(select(Sku))
    assert flour and oil and spice and pouch_200 and carton and recipe and pkt_uom and sku_200

    # Add 500 g SKU and ensure enough stock for 2 runs
    fg_500 = Item(
        sku_code="FG-MURUKKU-500G",
        name="Murukku 500 g",
        item_type="FINISHED",
        base_uom_id=pkt_uom.id,
        hsn_code="21069099",
        gst_rate=Decimal("5.00"),
    )
    db_session.add(fg_500)
    db_session.flush()
    sku_500 = Sku(
        finished_item_id=fg_500.id,
        recipe_id=recipe.id,
        pack_size_g=Decimal("500.00"),
        pouch_item_id=pouch_200.id,
        carton_item_id=carton.id,
        packets_per_carton=10,
        selling_price=Decimal("120.00"),
    )
    db_session.add(sku_500)
    record_movement(
        db_session,
        item_id=oil.id,
        qty_delta=Decimal("50"),
        movement_type="OPENING",
        source_doc_type="OPENING",
        source_doc_id=99,
        user_id=1,
        unit_cost=Decimal("140"),
    )
    record_movement(
        db_session,
        item_id=flour.id,
        qty_delta=Decimal("100"),
        movement_type="OPENING",
        source_doc_type="OPENING",
        source_doc_id=99,
        user_id=1,
        unit_cost=Decimal("42"),
    )
    db_session.commit()

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})

    # Run A (200 g): 100 pkts = 20 kg
    run_a = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku_200.id,
            "batches_count": "1",
            "run_date": "2026-11-15",
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "100",
            "damaged_pouches": "0",
            "cartons_used": "5",
        },
    ).json()

    # Run B (500 g): 120 pkts = 60 kg (total month kg = 80 kg -> 25% / 75%)
    run_b = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku_500.id,
            "batches_count": "1",
            "run_date": "2026-11-20",
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "120",
            "damaged_pouches": "0",
            "cartons_used": "12",
        },
    ).json()

    # Monthly overhead ₹4,000 -> Run A gets ₹1,000 (20/80), Run B gets ₹3,000 (60/80)
    assert (
        client.post(
            "/api/costing/overheads",
            json={
                "production_run_id": None,
                "month_key": "2026-11",
                "category": "GAS_POWER",
                "amount": "4000.00",
                "notes": "Monthly factory EB + gas",
            },
        ).status_code
        == 201
    )

    by_id = {c["run_id"]: c for c in client.get("/api/costing/runs").json()}
    assert by_id[run_a["id"]]["allocated_monthly_overhead"] == "1000.00"
    assert by_id[run_b["id"]]["allocated_monthly_overhead"] == "3000.00"

    # Auditor cannot post overhead
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    assert (
        client.post(
            "/api/costing/overheads",
            json={"month_key": "2026-11", "category": "OTHER", "amount": "100"},
        ).status_code
        == 403
    )
