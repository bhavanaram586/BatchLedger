from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Sku, Uom
from app.models.production import Batch, ProductionRun
from app.models.stock import StockBalance
from app.services.production import compute_variance
from app.services.stock import reconcile_stock_ledger


def test_variance_tolerance_strict_boundary() -> None:
    # Exactly 3.00% is NOT flagged ("beyond 3%")
    var_pos_exact, flag_pos_exact = compute_variance(Decimal("100"), Decimal("103"), Decimal("3.00"))
    assert var_pos_exact == Decimal("3.00")
    assert flag_pos_exact is False

    var_neg_exact, flag_neg_exact = compute_variance(Decimal("100"), Decimal("97"), Decimal("3.00"))
    assert var_neg_exact == Decimal("-3.00")
    assert flag_neg_exact is False

    # Strictly beyond 3% IS flagged
    var_pos_over, flag_pos_over = compute_variance(Decimal("100"), Decimal("103.01"), Decimal("3.00"))
    assert var_pos_over == Decimal("3.01")
    assert flag_pos_over is True

    var_neg_over, flag_neg_over = compute_variance(Decimal("100"), Decimal("96.99"), Decimal("3.00"))
    assert var_neg_over == Decimal("-3.01")
    assert flag_neg_over is True


def test_benchmark_production_run_variances_batches_and_stock(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and sku

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})

    # Step 1: Purchase 60 kg flour @ ₹45
    pur = client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": str(date.today()),
            "lines": [{"item_id": flour.id, "qty": "60", "uom_id": kg.id, "unit_rate": "45"}],
        },
    )
    assert pur.status_code == 201

    # Step 2 & 3: 1 batch, 40 kg flour, 10.5 l oil, 1.2 kg spice; 188 good, 6 damaged, 9 cartons
    run_date = date.today()
    resp = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku.id,
            "batches_count": "1",
            "run_date": str(run_date),
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10.5"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "188",
            "damaged_pouches": "6",
            "cartons_used": "9",
            "scrap_kg": "0.5",
            "notes": "Benchmark batch",
        },
    )
    assert resp.status_code == 201
    run_json = resp.json()

    assert run_json["expected_packets"] == "200.0000"
    assert run_json["good_packets"] == "188.0000"
    assert run_json["yield_variance_pct"] == "-6.00"
    assert run_json["yield_flagged"] is True

    # Material cost: 40*43.125 (1725) + 10.5*140 (1470) + 1.2*200 (240) = 3435.00
    assert run_json["material_cost"] == "3435.00"
    # Packaging cost: 194*2.50 (485) + 9*15 (135) = 620.00
    assert run_json["packaging_cost"] == "620.00"
    assert run_json["total_cost"] == "4055.00"

    issues_by_code = {i["item"]["sku_code"]: i for i in run_json["issues"]}
    assert issues_by_code["RAW-OIL"]["variance_pct"] == "5.00"
    assert issues_by_code["RAW-OIL"]["is_flagged"] is True
    assert issues_by_code["RAW-FLOUR"]["variance_pct"] == "0.00"
    assert issues_by_code["RAW-FLOUR"]["is_flagged"] is False

    # Batch expiry = run_date + 90 days
    batch_json = run_json["output"]["batch"]
    assert batch_json["qty_produced"] == "188.0000"
    assert batch_json["expiry_date"] == str(run_date + timedelta(days=90))

    # Closing balances match Section 6
    balances = {b.item.sku_code: b.qty_on_hand for b in db_session.scalars(select(StockBalance)).all()}
    assert balances["RAW-FLOUR"] == Decimal("120.0000")
    assert balances["RAW-OIL"] == Decimal("19.5000")
    assert balances["RAW-SPICE"] == Decimal("3.8000")
    assert balances["PKG-POUCH-200G"] == Decimal("306.0000")
    assert balances["PKG-CARTON-20"] == Decimal("21.0000")
    assert balances["FG-MURUKKU-200G"] == Decimal("238.0000")

    assert reconcile_stock_ledger(db_session)["ok"] is True


def test_production_run_rolls_back_atomically_on_shortage(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and sku

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    # Request 50 cartons when only 30 are on hand -> must roll back flour/oil/spice too
    resp = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku.id,
            "batches_count": "1",
            "run_date": str(date.today()),
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "188",
            "damaged_pouches": "0",
            "cartons_used": "50",
            "scrap_kg": "0",
        },
    )
    assert resp.status_code == 409
    assert "short by 20.0000" in resp.json()["detail"]

    assert db_session.scalar(select(ProductionRun)) is None
    flour_bal = db_session.get(StockBalance, flour.id)
    assert flour_bal.qty_on_hand == Decimal("100.0000")
    assert reconcile_stock_ledger(db_session)["ok"] is True


def test_auditor_and_salesman_cannot_record_production_run(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    assert sku is not None
    for username, pwd in [("auditor", "Audit@123"), ("salesman.a", "Salesman@123")]:
        client.post("/api/auth/login", json={"username": username, "password": pwd})
        resp = client.post(
            "/api/production/runs",
            json={
                "sku_id": sku.id,
                "batches_count": "1",
                "run_date": str(date.today()),
                "raw_issues": [{"item_id": 1, "actual_qty": "40"}],
                "good_packets": "188",
            },
        )
        assert resp.status_code == 403
