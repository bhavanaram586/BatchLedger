import io
from datetime import date

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select

from app.models.masters import Item, Party, Sku, Uom


def test_all_seven_reports_and_exports_for_auditor(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and retailer_a and sku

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

    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "rep-test-0001",
            "customer_id": retailer_a.id,
            "order_date": str(today),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    ).json()

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "APPROVE"})
    client.post("/api/billing/invoices", json={"order_id": ord_a["id"], "invoice_date": str(today)})
    client.post("/api/billing/dispatches", json={"order_id": ord_a["id"], "dispatch_date": str(today)})
    client.post(
        "/api/payments",
        json={"customer_id": retailer_a.id, "payment_date": str(today), "amount": "4000", "mode": "UPI"},
    )

    # Auditor reads all 7 reports + exports (read-only)
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    q = f"?date_from={today.isoformat()}&date_to={today.isoformat()}"

    sales = client.get(f"/api/reports/sales{q}").json()
    assert len(sales["invoices"]) == 1
    assert sales["invoices"][0]["grand_total"] == "7875.00"

    gst = client.get(f"/api/reports/gst{q}").json()
    assert gst["gstr1"]["b2b"][0]["gstin"] == "33AABCR1234A1Z5"
    assert gst["gstr1"]["hsn_summary"][0]["hsn_code"] == "21069099"
    assert gst["gstr3b"]["section_3_1_a_net"]["taxable_value"] == "7500.00"
    assert gst["gstr3b"]["section_3_1_a_net"]["cgst"] == "187.50"

    purchases = client.get(f"/api/reports/purchases{q}").json()
    assert len(purchases) == 1
    assert purchases[0]["line_total"] == "2700.00"

    stock_sum = {r["sku_code"]: r for r in client.get(f"/api/reports/stock-summary{q}").json()}
    assert stock_sum["RAW-FLOUR"]["opening_qty"] == "100.0000"
    assert stock_sum["RAW-FLOUR"]["receipts_qty"] == "60.0000"
    assert stock_sum["RAW-FLOUR"]["issues_qty"] == "40.0000"
    assert stock_sum["RAW-FLOUR"]["closing_qty"] == "120.0000"

    ledger = client.get(f"/api/reports/stock-ledger{q}&item_id={flour.id}").json()
    assert ledger[-1]["running_balance"] == "120.0000"

    prod = client.get(f"/api/reports/production{q}").json()
    assert prod[0]["wa_cost_per_packet"] == "31.14"
    assert prod[0]["fifo_cost_per_packet"] == "30.90"

    coll = client.get(f"/api/reports/collections{q}").json()
    assert coll["collections"][0]["amount"] == "4000.00"
    assert coll["ageing"][0]["total_outstanding"] == "3875.00"

    # Excel, CSV, PDF exports
    xlsx_resp = client.get(f"/api/reports/sales/export?format=xlsx&date_from={today}&date_to={today}")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert "7875.00" in [str(c.value) for c in wb.active[4]]

    csv_resp = client.get(f"/api/reports/gst/export?format=csv&date_from={today}&date_to={today}")
    assert csv_resp.status_code == 200
    assert "33AABCR1234A1Z5" in csv_resp.text

    pdf_resp = client.get(f"/api/reports/production/export?format=pdf&date_from={today}&date_to={today}")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    # Salesman cannot access auditor reports
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    assert client.get("/api/reports/gst").status_code == 403
