from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.billing import AuditLog, Invoice
from app.models.masters import Item, Party, Sku, Uom
from app.models.production import Batch
from app.models.stock import StockBalance
from app.services.gst import amount_in_words_inr, compute_line_tax, get_fy_label


def test_gst_split_and_round_half_up_and_fy_labels() -> None:
    # Intra-state TN (33 -> 33): 7500.00 @ 5% -> 187.50 CGST + 187.50 SGST = 7875.00
    tn = compute_line_tax(
        qty=Decimal("150"),
        unit_price=Decimal("50.00"),
        gst_rate=Decimal("5.00"),
        seller_state_code="33",
        buyer_state_code="33",
    )
    assert tn.taxable_value == Decimal("7500.00")
    assert tn.cgst == Decimal("187.50")
    assert tn.sgst == Decimal("187.50")
    assert tn.igst == Decimal("0.00")
    assert tn.line_total == Decimal("7875.00")

    # Inter-state KA (33 -> 29): 6000.00 @ 5% -> 300.00 IGST = 6300.00
    ka = compute_line_tax(
        qty=Decimal("120"),
        unit_price=Decimal("50.00"),
        gst_rate=Decimal("5.00"),
        seller_state_code="33",
        buyer_state_code="29",
    )
    assert ka.taxable_value == Decimal("6000.00")
    assert ka.cgst == Decimal("0.00")
    assert ka.sgst == Decimal("0.00")
    assert ka.igst == Decimal("300.00")
    assert ka.line_total == Decimal("6300.00")

    # ROUND_HALF_UP check: 10.05 * 2.5% = 0.25125 -> 0.25; 10.20 * 2.5% = 0.255 -> 0.26
    half_up = compute_line_tax(
        qty=Decimal("1"),
        unit_price=Decimal("10.20"),
        gst_rate=Decimal("5.00"),
        seller_state_code="33",
        buyer_state_code="33",
    )
    assert half_up.cgst == Decimal("0.26")
    assert half_up.sgst == Decimal("0.26")

    # Indian FY Apr-Mar boundary
    assert get_fy_label(date(2026, 3, 31)) == "2025-26"
    assert get_fy_label(date(2026, 4, 1)) == "2026-27"
    assert get_fy_label(date(2026, 11, 27)) == "2026-27"

    assert amount_in_words_inr(Decimal("7875.00")) == "Rupees Seven Thousand Eight Hundred Seventy Five Only"


def test_invoice_fy_numbering_fefo_dispatch_credit_note_and_audit(client: TestClient, db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    supplier = db_session.scalar(select(Party).where(Party.party_type == "SUPPLIER"))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    sku = db_session.scalar(select(Sku))
    assert flour and oil and spice and kg and supplier and retailer_a and sku

    # Setup 238 FG stock: 50 in OPENING-BATCH-01 (older expiry) + 188 in new run batch (newer expiry)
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
        },
    )

    # Order 150 pkts for Retailer A
    client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    ord_a = client.post(
        "/api/sales/orders",
        json={
            "client_uuid": "inv-test-0001-0000-0000-000000000001",
            "customer_id": retailer_a.id,
            "order_date": str(date.today()),
            "lines": [{"sku_id": sku.id, "ordered_qty": "150"}],
        },
    ).json()

    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    client.post(f"/api/sales/orders/{ord_a['id']}/decision", json={"action": "APPROVE"})

    # Post GST invoice
    inv_date = date(2026, 11, 27)
    inv_resp = client.post(
        "/api/billing/invoices",
        json={"order_id": ord_a["id"], "invoice_date": str(inv_date)},
    )
    assert inv_resp.status_code == 201
    inv = inv_resp.json()
    assert inv["invoice_no"] == "INV/2026-27/0001"
    assert inv["taxable_value"] == "7500.00"
    assert inv["cgst_total"] == "187.50"
    assert inv["sgst_total"] == "187.50"
    assert inv["igst_total"] == "0.00"
    assert inv["grand_total"] == "7875.00"
    assert "wa.me/?text=" in inv["whatsapp_url"]

    # Immutability: no PUT/DELETE on invoices
    assert client.delete(f"/api/billing/invoices/{inv['id']}").status_code == 405

    # HTML & PDF invoice rendering
    html_resp = client.get(f"/api/billing/invoices/{inv['id']}/html")
    assert html_resp.status_code == 200
    assert "INV/2026-27/0001" in html_resp.text
    assert "7875.00" in html_resp.text

    pdf_resp = client.get(f"/api/billing/invoices/{inv['id']}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # FEFO dispatch: should consume 50 from OPENING-BATCH-01 first, then 100 from new batch (leaving 88)
    dsp_resp = client.post(
        "/api/billing/dispatches",
        json={"order_id": ord_a["id"], "dispatch_date": str(inv_date), "vehicle_notes": "TN45 Tempo"},
    )
    assert dsp_resp.status_code == 201
    dsp = dsp_resp.json()
    assert len(dsp["lines"]) == 2
    assert dsp["lines"][0]["qty"] == "50.0000"
    assert dsp["lines"][1]["qty"] == "100.0000"

    bal = db_session.get(StockBalance, sku.finished_item_id)
    db_session.refresh(bal)
    assert bal.qty_on_hand == Decimal("88.0000")
    assert bal.qty_reserved == Decimal("0.0000")

    open_batch = db_session.scalar(select(Batch).where(Batch.batch_no == "OPENING-BATCH-01"))
    assert open_batch.qty_remaining == Decimal("0.0000")

    # Credit note (partial 10% for transit damage without restock)
    cn_resp = client.post(
        "/api/billing/credit-notes",
        json={
            "invoice_id": inv["id"],
            "credit_date": str(inv_date),
            "reason": "10% transit damage allowance",
            "proportion": "0.10",
            "restock_fg": False,
        },
    )
    assert cn_resp.status_code == 201
    cn = cn_resp.json()
    assert cn["credit_note_no"] == "CN/2026-27/0001"
    assert cn["total_amount"] == "787.50"

    inv_row = db_session.get(Invoice, inv["id"])
    db_session.refresh(inv_row)
    assert inv_row.status == "PARTIALLY_CREDITED"

    # Audit log captured POSTED, DISPATCHED, and ISSUED
    actions = [a.action for a in db_session.scalars(select(AuditLog)).all()]
    assert "POSTED" in actions
    assert "DISPATCHED" in actions
    assert "ISSUED" in actions
