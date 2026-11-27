import xml.etree.ElementTree as ET
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Party, Sku


def test_production_plan_tally_xml_and_einvoice_json_mock(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    distributor_b = db_session.scalar(select(Party).where(Party.name == "Distributor B"))
    assert sku and retailer_a and distributor_b

    today = date.today()
    # Adjust FG up by 38 -> 88 total on hand (opening 50 + 38)
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(
        "/api/stock/adjust",
        json={"item_id": sku.finished_item_id, "qty_delta": "38", "unit_cost": "31", "reason": "Test stock"},
    )

    # Order 40 for Retailer A (approved & invoiced) + 120 for Distributor B (pending -> 48 available, 72 short -> 1 batch)
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "stretch-a-0001",
            "customer_id": retailer_a.id,
            "order_date": str(today),
            "lines": [{"sku_id": sku.id, "ordered_qty": "40"}],
        },
    ).json()

    client.post("/api/auth/login", json={"username": "salesman.b", "password": "Salesman@123"})
    client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "stretch-b-0001",
            "customer_id": distributor_b.id,
            "order_date": str(today),
            "lines": [{"sku_id": sku.id, "ordered_qty": "120"}],
        },
    )

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "APPROVE"})
    inv = client.post(
        "/api/billing/invoices",
        json={"order_id": ord_a["id"], "invoice_date": str(today)},
    ).json()

    # 1. Production plan from pending orders
    plan = client.get("/api/production/plan").json()
    assert len(plan["sku_plans"]) == 1
    assert plan["sku_plans"][0]["pending_order_qty"] == "120.0000"
    assert plan["sku_plans"][0]["available_fg_qty"] == "48.0000"
    assert plan["sku_plans"][0]["net_shortage_qty"] == "72.0000"
    assert plan["sku_plans"][0]["recommended_batches"] == 1
    req_by_name = {m["item_name"]: m["required_qty"] for m in plan["material_requirements"]}
    assert req_by_name["Rice & Besan Flour"] == "40.0000"

    # 2. Tally XML export
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    xml_resp = client.get(f"/api/reports/tally-xml?date_from={today}&date_to={today}")
    assert xml_resp.status_code == 200
    root = ET.fromstring(xml_resp.content)
    vch_no = root.find(".//VOUCHER/VOUCHERNUMBER")
    assert vch_no is not None and vch_no.text == inv["invoice_no"]

    # 3. E-Invoice JSON mock
    einv = client.get(f"/api/billing/invoices/{inv['id']}/einvoice-json").json()
    assert einv["Version"] == "1.1"
    assert len(einv["Irn"]) == 64
    assert einv["DocDtls"]["No"] == inv["invoice_no"]
    assert einv["ValDtls"]["TotInvVal"] == "2100.00"
