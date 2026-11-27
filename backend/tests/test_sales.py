from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Sku, Uom
from app.models.sales import SalesOrder
from app.models.stock import StockBalance


def _setup_238_fg_stock(client: TestClient, db_session) -> Sku:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and sku

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": str(date.today()),
            "lines": [{"item_id": flour.id, "qty": "60", "uom_id": kg.id, "unit_rate": "45"}],
        },
    )
    client.post(
        "/api/production/runs",
        json={
            "sku_id": sku.id,
            "batches_count": "1",
            "run_date": str(date.today()),
            "raw_issues": [
                {"item_id": flour.id, "actual_qty": "40"},
                {"item_id": oil.id, "actual_qty": "10.5"},
                {"item_id": spice.id, "actual_qty": "1.2"},
            ],
            "good_packets": "188",
            "damaged_pouches": "6",
            "cartons_used": "9",
            "scrap_kg": "0",
        },
    )
    return sku


def test_salesman_scoping_and_client_uuid_idempotency(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    distributor_b = db_session.scalar(select(Party).where(Party.name == "Distributor B"))
    assert sku and retailer_a and distributor_b

    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})

    # Cannot order for Distributor B (assigned to salesman.b)
    forbidden = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "11111111-1111-1111-1111-111111111111",
            "customer_id": distributor_b.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "10"}],
        },
    )
    assert forbidden.status_code == 403

    # Valid order for Retailer A
    uid = "22222222-2222-2222-2222-222222222222"
    first = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": uid,
            "customer_id": retailer_a.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    )
    assert first.status_code == 201
    assert first.json()["idempotent_replay"] is False
    assert first.json()["lines"][0]["unit_price"] == "50.00"

    # Resend with same client_uuid -> idempotent 200 replay, single DB row
    replay = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": uid,
            "customer_id": retailer_a.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["id"] == first.json()["id"]
    assert len(db_session.scalars(select(SalesOrder)).all()) == 1


def test_reservation_shortage_partial_and_batch_suggestion(client: TestClient, db_session) -> None:
    sku = _setup_238_fg_stock(client, db_session)
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    distributor_b = db_session.scalar(select(Party).where(Party.name == "Distributor B"))
    assert retailer_a and distributor_b

    # Salesman A orders 150 pkts for Retailer A
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "aaaa0001-0000-0000-0000-000000000001",
            "customer_id": retailer_a.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    ).json()

    # Salesman B orders 120 pkts for Distributor B
    client.post("/api/auth/login", json={"username": "salesman.b", "password": "Salesman@123"})
    ord_b = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "bbbb0001-0000-0000-0000-000000000002",
            "customer_id": distributor_b.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "120"}],
        },
    ).json()

    # Salesman B cannot see Salesman A's order
    b_orders = client.get("/api/sales/orders").json()
    assert [o["id"] for o in b_orders] == [ord_b["id"]]

    # Admin approves Order A (150 reserved out of 238 -> 88 available)
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    app_a = client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "APPROVE"})
    assert app_a.status_code == 200
    assert app_a.json()["status"] == "APPROVED"

    bal = db_session.get(StockBalance, sku.finished_item_id)
    db_session.refresh(bal)
    assert bal.qty_on_hand == Decimal("238.0000")
    assert bal.qty_reserved == Decimal("150.0000")

    # Inbox now shows Order B short by 32 pkts -> 1 batch of Murukku 200 g
    inbox = client.get("/api/sales/orders").json()
    b_view = next(o for o in inbox if o["id"] == ord_b["id"])
    cov = b_view["lines"][0]["coverage"]
    assert cov["available"] == "88.0000"
    assert cov["shortage"] == "32.0000"
    assert cov["suggested_batches"] == 1
    assert "short 32 packets -> 1 batch of Murukku 200 g" in cov["suggestion_text"]

    # Full APPROVE of Order B blocked (409)
    fail_b = client.post(f"/api/sales/orders/{ord_b['id']}/decision", json={"action": "APPROVE"})
    assert fail_b.status_code == 409
    assert "short by 32.0000" in fail_b.json()["detail"]

    # Partial approve allocates 88 and keeps 32 as backorder
    part_b = client.post(f"/api/sales/orders/{ord_b['id']}/decision", json={"action": "PARTIAL"})
    assert part_b.status_code == 200
    assert part_b.json()["status"] == "PARTIAL"
    assert part_b.json()["lines"][0]["approved_qty"] == "88.0000"
    assert part_b.json()["lines"][0]["backorder_qty"] == "32.0000"


def test_price_override_requires_reason_and_auditor_read_only(client: TestClient, db_session) -> None:
    sku = db_session.scalar(select(Sku))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    assert sku and retailer_a

    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "cccc0001-0000-0000-0000-000000000003",
            "customer_id": retailer_a.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "10"}],
        },
    ).json()

    # Auditor cannot approve
    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    assert client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "HOLD"}).status_code == 403

    # Admin override without reason rejected
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    line_id = ord_a["lines"][0]["id"]
    bad = client.post(
        f"/api/sales/orders/{ord_a['id']}/decision",
        json={
            "action": "APPROVE",
            "lines": [{"line_id": line_id, "unit_price_override": "49.00", "price_override_reason": ""}],
        },
    )
    assert bad.status_code == 400

    # With reason succeeds
    good = client.post(
        f"/api/sales/orders/{ord_a['id']}/decision",
        json={
            "action": "APPROVE",
            "lines": [{"line_id": line_id, "unit_price_override": "49.00", "price_override_reason": "Festival scheme"}],
        },
    )
    assert good.status_code == 200
    assert good.json()["lines"][0]["unit_price"] == "49.00"
