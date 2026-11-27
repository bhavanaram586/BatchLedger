from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Sku, Uom


def test_owner_dashboard_alerts_costing_and_shortages(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    distributor_b = db_session.scalar(select(Party).where(Party.name == "Distributor B"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and retailer_a and distributor_b and sku

    today = date.today()
    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": str(today),
            "lines": [{"item_id": flour.id, "qty": "60", "uom_id": kg.id, "unit_rate": "45"}],
        },
    )
    run = client.post(
        "/api/production/runs",
        json={
            "sku_id": sku.id,
            "batches_count": "1",
            "run_date": str(today),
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
    client.post(
        "/api/costing/overheads",
        json={"production_run_id": run["id"], "month_key": today.strftime("%Y-%m"), "category": "LABOUR", "amount": "1200"},
    )
    client.post(
        "/api/costing/overheads",
        json={"production_run_id": run["id"], "month_key": today.strftime("%Y-%m"), "category": "GAS_POWER", "amount": "600"},
    )

    # Order A (150) & Order B (120)
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "dash-a-0001",
            "customer_id": retailer_a.id,
            "order_date": str(today),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    ).json()
    client.post("/api/auth/login", json={"username": "salesman.b", "password": "Salesman@123"})
    client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "dash-b-0001",
            "customer_id": distributor_b.id,
            "order_date": str(today),
            "lines": [{"sku_id": sku.id, "ordered_qty": "120"}],
        },
    )

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "APPROVE"})
    client.post("/api/billing/invoices", json={"order_id": ord_a["id"], "invoice_date": str(today)})
    client.post("/api/billing/dispatches", json={"order_id": ord_a["id"], "dispatch_date": str(today)})
    client.post(
        "/api/payments",
        json={"customer_id": retailer_a.id, "payment_date": str(today), "amount": "4000", "mode": "UPI"},
    )

    # Owner dashboard assertions
    client.post("/api/auth/login", json={"username": "owner", "password": "Owner@123"})
    dash = client.get(f"/api/dashboard/owner?target_date={today.isoformat()}").json()

    assert dash["todays_orders_count"] == 2
    assert dash["total_outstanding"] == "3875.00"
    assert dash["reconciliation"]["ok"] is True

    # Low stock: Oil is 19.5 <= 20 reorder level
    low_codes = {l["sku_code"] for l in dash["low_stock_alerts"]}
    assert "RAW-OIL" in low_codes

    # Variance alerts include YIELD (-6.00) and RAW-OIL (+5.00)
    var_items = {(v["category"], v["variance_pct"]) for v in dash["variance_alerts"]}
    assert ("YIELD", "-6.00") in var_items
    assert ("RAW", "5.00") in var_items

    # Cost per packet per SKU
    assert dash["cost_per_packet_by_sku"][0]["wa_cost_per_packet"] == "31.14"

    # Shortage for Distributor B: 32 pkts -> 1 batch
    assert len(dash["shortages"]) == 1
    assert dash["shortages"][0]["shortage_qty"] == "32.0000"
    assert dash["shortages"][0]["suggested_batches"] == 1

    # Salesman blocked from owner dashboard
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    assert client.get("/api/dashboard/owner").status_code == 403
