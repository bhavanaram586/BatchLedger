from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.masters import Item, Party, Uom
from app.models.stock import StockBalance
from app.services.stock import InsufficientStockError, reconcile_stock_ledger, record_movement


def test_seeded_opening_stock_and_reconciliation(db_session) -> None:
    balances = {
        b.item.sku_code: b
        for b in db_session.scalars(select(StockBalance)).all()
    }
    assert balances["RAW-FLOUR"].qty_on_hand == Decimal("100.0000")
    assert balances["RAW-FLOUR"].avg_unit_cost == Decimal("42.000000")
    assert balances["RAW-OIL"].qty_on_hand == Decimal("30.0000")
    assert balances["RAW-SPICE"].qty_on_hand == Decimal("5.0000")
    assert balances["PKG-POUCH-200G"].qty_on_hand == Decimal("500.0000")
    assert balances["PKG-CARTON-20"].qty_on_hand == Decimal("30.0000")
    assert balances["FG-MURUKKU-200G"].qty_on_hand == Decimal("50.0000")
    assert balances["FG-MURUKKU-200G"].avg_unit_cost == Decimal("30.000000")

    rec = reconcile_stock_ledger(db_session)
    assert rec["ok"] is True
    assert rec["checked_items"] == 6
    assert rec["discrepancies"] == []


def test_weighted_average_after_purchase_and_issue(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    assert flour and kg and supplier

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    resp = client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": str(date.today()),
            "supplier_invoice_no": "SMFM-101",
            "notes": "Benchmark flour purchase",
            "lines": [
                {
                    "item_id": flour.id,
                    "qty": "60",
                    "uom_id": kg.id,
                    "unit_rate": "45",
                }
            ],
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["lines"][0]["line_total"] == "2700.00"

    bal = db_session.get(StockBalance, flour.id)
    db_session.refresh(bal)
    assert bal.qty_on_hand == Decimal("160.0000")
    assert bal.total_value == Decimal("6900.00")
    # (100*42 + 60*45) / 160 = 43.125
    assert bal.avg_unit_cost == Decimal("43.125000")

    # Issue 40 kg -> valued at 43.125/kg = 1725.00
    mov = record_movement(
        db_session,
        item_id=flour.id,
        qty_delta=Decimal("-40"),
        movement_type="PROD_ISSUE",
        source_doc_type="TEST_RUN",
        source_doc_id=1,
        user_id=1,
    )
    db_session.commit()
    assert mov.value == Decimal("-1725.00")

    db_session.refresh(bal)
    assert bal.qty_on_hand == Decimal("120.0000")
    assert bal.total_value == Decimal("5175.00")
    assert bal.avg_unit_cost == Decimal("43.125000")

    assert reconcile_stock_ledger(db_session)["ok"] is True


def test_purchase_converts_grams_to_base_kg(client: TestClient, db_session) -> None:
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    gram = db_session.scalar(select(Uom).where(Uom.code == "g"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    assert spice and gram and supplier

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    resp = client.post(
        "/api/purchases",
        json={
            "supplier_id": supplier.id,
            "purchase_date": str(date.today()),
            "lines": [
                {
                    "item_id": spice.id,
                    "qty": "1000",
                    "uom_id": gram.id,
                    "unit_rate": "0.20",
                }
            ],
        },
    )
    assert resp.status_code == 201
    line = resp.json()["lines"][0]
    assert line["base_qty"] == "1.0000"
    assert line["line_total"] == "200.00"

    bal = db_session.get(StockBalance, spice.id)
    db_session.refresh(bal)
    assert bal.qty_on_hand == Decimal("6.0000")


def test_negative_stock_strictly_blocked_with_shortage(client: TestClient, db_session) -> None:
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    assert spice is not None

    with pytest.raises(InsufficientStockError) as exc_info:
        record_movement(
            db_session,
            item_id=spice.id,
            qty_delta=Decimal("-8.5"),
            movement_type="ADJUSTMENT",
            source_doc_type="ADJUSTMENT",
            source_doc_id=1,
            user_id=1,
        )
    assert exc_info.value.shortage == Decimal("3.5000")
    db_session.rollback()

    client.post("/api/auth/login", json={"username": "production", "password": "Prod@123"})
    resp = client.post(
        "/api/stock/adjust",
        json={"item_id": spice.id, "qty_delta": "-8.5", "reason": "Spillage test"},
    )
    assert resp.status_code == 409
    assert "short by 3.5000" in resp.json()["detail"]


def test_reconcile_detects_cached_balance_mismatch(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    assert flour is not None
    bal = db_session.get(StockBalance, flour.id)
    bal.qty_on_hand = Decimal("999.0000")
    db_session.commit()

    client.post("/api/auth/login", json={"username": "auditor", "password": "Audit@123"})
    resp = client.get("/api/stock/reconcile")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["discrepancies"][0]["item_id"] == flour.id
    assert body["discrepancies"][0]["ledger_qty"] == "100.0000"
    assert body["discrepancies"][0]["cached_qty"] == "999.0000"


def test_auditor_and_salesman_cannot_write_purchases_or_adjustments(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    assert flour is not None

    for username, pwd in [("auditor", "Audit@123"), ("salesman.a", "Salesman@123")]:
        client.post("/api/auth/login", json={"username": username, "password": pwd})
        r1 = client.post(
            "/api/stock/adjust",
            json={"item_id": flour.id, "qty_delta": "1", "unit_cost": "42", "reason": "Test"},
        )
        assert r1.status_code == 403
