from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.billing import Invoice
from app.models.masters import Party, Sku


def _create_invoice_for_retailer_a(client: TestClient, db_session, qty: str, inv_date: date) -> dict:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a

    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_resp = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": f"pay-test-{inv_date.isoformat()}-{qty}",
            "customer_id": retailer_a.id,
            "order_date": str(inv_date),
            "lines": [{"sku_id": sku.id, "ordered_qty": qty}],
        },
    )
    assert ord_resp.status_code == 201
    order_id = ord_resp.json()["id"]

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    dec = client.post(f"/api/sales/orders/{order_id}/decision", json={"action": "APPROVE"})
    assert dec.status_code == 200
    inv = client.post("/api/billing/invoices", json={"order_id": order_id, "invoice_date": str(inv_date)})
    assert inv.status_code == 201
    return inv.json()


def test_benchmark_payment_and_outstanding(client: TestClient, db_session) -> None:
    # Opening FG is 50; add 100 via adjustment so 150 can be approved & invoiced (₹7,875.00)
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(
        "/api/stock/adjust",
        json={"item_id": sku.finished_item_id, "qty_delta": "150", "unit_cost": "31", "reason": "Test stock"},
    )

    inv = _create_invoice_for_retailer_a(client, db_session, "150", date(2026, 11, 27))
    assert inv["grand_total"] == "7875.00"

    # Step 7: Payment ₹4,000 from Retailer A -> outstanding ₹3,875.00
    pay = client.post(
        "/api/payments",
        json={
            "customer_id": retailer_a.id,
            "payment_date": "2026-11-27",
            "amount": "4000.00",
            "mode": "UPI",
            "reference": "UPI-9988",
            "allocations": [{"invoice_id": inv["id"], "allocated_amount": "4000.00"}],
        },
    )
    assert pay.status_code == 201
    assert pay.json()["payment_no"] == "PAY/2026-27/0001"

    ageing = client.get("/api/payments/ageing?as_of_date=2026-11-27").json()
    assert len(ageing) == 1
    assert ageing[0]["total_invoiced"] == "7875.00"
    assert ageing[0]["total_paid"] == "4000.00"
    assert ageing[0]["total_outstanding"] == "3875.00"
    assert ageing[0]["bucket_0_30"] == "3875.00"

    # Over-allocation rejected
    bad_pay = client.post(
        "/api/payments",
        json={
            "customer_id": retailer_a.id,
            "payment_date": "2026-11-27",
            "amount": "5000.00",
            "mode": "CASH",
            "allocations": [{"invoice_id": inv["id"], "allocated_amount": "4000.00"}],
        },
    )
    assert bad_pay.status_code == 400


def test_ageing_buckets_and_credit_limit_warning(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a  # credit_limit = 15,000

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(
        "/api/stock/adjust",
        json={"item_id": sku.finished_item_id, "qty_delta": "400", "unit_cost": "31", "reason": "Test stock"},
    )

    as_of = date(2026, 11, 27)
    # 10 days old (0-30), 45 days old (31-60), 75 days old (61-90), 100 days old (90+)
    _create_invoice_for_retailer_a(client, db_session, "20", as_of - timedelta(days=10))   # 1050.00
    _create_invoice_for_retailer_a(client, db_session, "40", as_of - timedelta(days=45))   # 2100.00
    _create_invoice_for_retailer_a(client, db_session, "60", as_of - timedelta(days=75))   # 3150.00
    _create_invoice_for_retailer_a(client, db_session, "100", as_of - timedelta(days=100)) # 5250.00

    ageing = client.get(f"/api/payments/ageing?as_of_date={as_of.isoformat()}").json()[0]
    assert ageing["bucket_0_30"] == "1050.00"
    assert ageing["bucket_31_60"] == "2100.00"
    assert ageing["bucket_61_90"] == "3150.00"
    assert ageing["bucket_90_plus"] == "5250.00"
    assert ageing["total_outstanding"] == "11550.00"

    # New order of 100 pkts (5,000) + existing 11,550 = 16,550 > 15,000 limit -> credit warning
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    new_ord = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "credit-warn-test-0001",
            "customer_id": retailer_a.id,
            "order_date": str(as_of),
            "lines": [{"sku_id": sku.id, "ordered_qty": "100"}],
        },
    ).json()

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    dec = client.post(f"/api/sales/orders/{new_ord['id']}/decision", json={"action": "APPROVE"}).json()
    assert "Credit limit warning" in dec["credit_warning"]
    assert "11550.00" in dec["credit_warning"]

    # Auditor cannot record payment
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    assert (
        client.post(
            "/api/payments",
            json={"customer_id": retailer_a.id, "payment_date": str(as_of), "amount": "100", "mode": "CASH"},
        ).status_code
        == 403
    )
