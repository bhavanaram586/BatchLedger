from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.masters import Party, Sku
from app.models.sales import SalesOrder
from app.models.stock import StockBalance


def test_offline_sync_replay_does_not_duplicate_or_double_reserve(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a

    uid = "offline-sync-0001-0000-0000-000000000001"
    payload = {
        "client_uuid": uid,
        "customer_id": retailer_a.id,
        "order_date": str(date.today()),
        "notes": "Taken offline in Trichy market",
        "lines": [{"sku_id": sku.id, "ordered_qty": "25"}],
    }

    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    r1 = client.post("/api/sales/orders", json=payload)
    assert r1.status_code == 201
    order_id = r1.json()["id"]

    # Admin approves and reserves 25 packets
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(f"/api/sales/orders/{order_id}/decision", json={"action": "APPROVE"})

    bal = db_session.get(StockBalance, sku.finished_item_id)
    db_session.refresh(bal)
    assert bal.qty_reserved == Decimal("25.0000")

    # Mobile app retries sending the same offline UUID after reconnect -> no-op, status stays APPROVED
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    r2 = client.post("/api/sales/orders", json=payload)
    assert r2.status_code == 200
    assert r2.json()["idempotent_replay"] is True
    assert r2.json()["id"] == order_id
    assert r2.json()["status"] == "APPROVED"

    assert db_session.scalar(select(func.count(SalesOrder.id))) == 1
    db_session.refresh(bal)
    assert bal.qty_reserved == Decimal("25.0000")
