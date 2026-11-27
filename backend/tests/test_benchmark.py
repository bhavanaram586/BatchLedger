"""
End-to-end Benchmark Scenario Test (Brief Section 6).

Executes all 9 benchmark steps directly through the domain `services/` layer
on top of the seeded master & opening-balance data and asserts every figure in
the Section 6 benchmark tables, including both Weighted Average and FIFO costing.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.models.auth import User
from app.models.masters import Item, Party, Sku, Uom
from app.models.stock import StockBalance
from app.services.costing import add_overhead, get_all_run_costing
from app.services.dispatch import dispatch_order
from app.services.gst import compute_line_tax, post_invoice_for_order
from app.services.payments import get_customer_outstanding, record_payment
from app.services.production import RawIssueInput, create_production_run
from app.services.purchases import PurchaseLineInput, create_purchase_grn
from app.services.reports import (
    report_collections_and_ageing,
    report_gst_summary,
    report_production,
    report_purchase_register,
    report_sales_register,
    report_stock_ledger,
    report_stock_summary,
)
from app.services.sales import compute_line_coverage, decide_sales_order, place_sales_order
from app.services.stock import reconcile_stock_ledger


def test_full_benchmark_scenario_service_layer(db_session) -> None:
    flour = db_session.scalar(select(Item).where(Item.sku_code == "RAW-FLOUR"))
    oil = db_session.scalar(select(Item).where(Item.sku_code == "RAW-OIL"))
    spice = db_session.scalar(select(Item).where(Item.sku_code == "RAW-SPICE"))
    pouch = db_session.scalar(select(Item).where(Item.sku_code == "PKG-POUCH-200G"))
    carton = db_session.scalar(select(Item).where(Item.sku_code == "PKG-CARTON-20"))
    fg = db_session.scalar(select(Item).where(Item.sku_code == "FG-MURUKKU-200G"))
    kg = db_session.scalar(select(Uom).where(Uom.code == "kg"))
    sku = db_session.scalar(select(Sku).where(Sku.finished_item_id == fg.id))

    supplier = db_session.scalar(select(Party).where(Party.name == "Sri Murugan Flour Mill"))
    retailer_a = db_session.scalar(select(Party).where(Party.name == "Retailer A"))
    distributor_b = db_session.scalar(select(Party).where(Party.name == "Distributor B"))

    salesman_a = db_session.scalar(select(User).where(User.username == "salesman.a"))
    salesman_b = db_session.scalar(select(User).where(User.username == "salesman.b"))
    admin = db_session.scalar(select(User).where(User.username == "admin"))
    prod_user = db_session.scalar(select(User).where(User.username == "production"))

    assert all(
        [flour, oil, spice, pouch, carton, fg, kg, sku, supplier, retailer_a, distributor_b, salesman_a, salesman_b, admin, prod_user]
    )

    scenario_date = date(2026, 11, 27)

    # Step 1: Purchase 60 kg flour @ ₹45
    create_purchase_grn(
        db_session,
        supplier_id=supplier.id,
        purchase_date=scenario_date,
        supplier_invoice_no="SMFM-BM-01",
        notes="Benchmark purchase",
        lines=[PurchaseLineInput(item_id=flour.id, qty=Decimal("60"), uom_id=kg.id, unit_rate=Decimal("45"))],
        user_id=prod_user.id,
    )
    flour_bal = db_session.get(StockBalance, flour.id)
    assert flour_bal.avg_unit_cost == Decimal("43.125000")

    # Step 2 & 3: Production run (1 batch, 40 kg flour, 10.5 l oil, 1.2 kg spice; 188 good, 6 damaged, 9 cartons)
    run = create_production_run(
        db_session,
        sku_id=sku.id,
        batches_count=Decimal("1"),
        run_date=scenario_date,
        raw_issues=[
            RawIssueInput(item_id=flour.id, actual_qty=Decimal("40")),
            RawIssueInput(item_id=oil.id, actual_qty=Decimal("10.5")),
            RawIssueInput(item_id=spice.id, actual_qty=Decimal("1.2")),
        ],
        good_packets=Decimal("188"),
        damaged_pouches=Decimal("6"),
        cartons_used=Decimal("9"),
        scrap_kg=Decimal("0"),
        notes="Benchmark run",
        user_id=prod_user.id,
    )

    assert db_session.get(StockBalance, fg.id).qty_on_hand == Decimal("238.0000")
    assert run.yield_variance_pct == Decimal("-6.00")
    assert run.yield_flagged is True

    issues_by_item = {iss.item_id: iss for iss in run.issues}
    assert issues_by_item[oil.id].variance_pct == Decimal("5.00")
    assert issues_by_item[oil.id].is_flagged is True

    # Step 4: Salesman A orders 150 pkts for Retailer A
    ord_a, replay_a = place_sales_order(
        db_session,
        client_uuid="bm-order-a-0001",
        customer_id=retailer_a.id,
        order_date=scenario_date,
        notes="Retailer A benchmark",
        lines=[
            # using SalesOrderLine input dataclass
            __import__("app.services.sales", fromlist=["OrderLineInput"]).OrderLineInput(
                sku_id=sku.id, ordered_qty=Decimal("150")
            )
        ],
        current_user=salesman_a,
    )
    assert replay_a is False

    # Step 5: Admin approves, GST invoice (CGST+SGST), dispatch (FEFO)
    decide_sales_order(
        db_session,
        order_id=ord_a.id,
        action="APPROVE",
        line_decisions=[],
        admin_user_id=admin.id,
    )
    inv_a = post_invoice_for_order(
        db_session,
        order_id=ord_a.id,
        invoice_date=scenario_date,
        admin_user_id=admin.id,
    )
    assert inv_a.taxable_value == Decimal("7500.00")
    assert inv_a.cgst_total == Decimal("187.50")
    assert inv_a.sgst_total == Decimal("187.50")
    assert inv_a.igst_total == Decimal("0.00")
    assert inv_a.grand_total == Decimal("7875.00")

    dispatch_order(
        db_session,
        order_id=ord_a.id,
        dispatch_date=scenario_date,
        vehicle_notes="TN45 Benchmark Tempo",
        admin_user_id=admin.id,
    )

    # Assert closing inventory numbers from Section 6 table
    assert db_session.get(StockBalance, flour.id).qty_on_hand == Decimal("120.0000")
    assert db_session.get(StockBalance, oil.id).qty_on_hand == Decimal("19.5000")
    assert db_session.get(StockBalance, spice.id).qty_on_hand == Decimal("3.8000")
    assert db_session.get(StockBalance, pouch.id).qty_on_hand == Decimal("306.0000")
    assert db_session.get(StockBalance, carton.id).qty_on_hand == Decimal("21.0000")
    assert db_session.get(StockBalance, fg.id).qty_on_hand == Decimal("88.0000")

    # Step 6: Salesman B orders 120 pkts for Distributor B -> shortage 32 pkts flagged; IGST check
    from app.services.sales import OrderLineInput

    ord_b, _ = place_sales_order(
        db_session,
        client_uuid="bm-order-b-0002",
        customer_id=distributor_b.id,
        order_date=scenario_date,
        notes="Distributor B benchmark",
        lines=[OrderLineInput(sku_id=sku.id, ordered_qty=Decimal("120"))],
        current_user=salesman_b,
    )
    cov_b = compute_line_coverage(db_session, ord_b.lines[0])
    assert cov_b.available == Decimal("88.0000")
    assert cov_b.shortage == Decimal("32.0000")
    assert cov_b.suggested_batches == 1

    dist_b_tax = compute_line_tax(
        qty=Decimal("120"),
        unit_price=Decimal("50.00"),
        gst_rate=Decimal("5.00"),
        seller_state_code="33",
        buyer_state_code="29",
    )
    assert dist_b_tax.taxable_value == Decimal("6000.00")
    assert dist_b_tax.igst == Decimal("300.00")
    assert dist_b_tax.line_total == Decimal("6300.00")

    # Step 7: Payment ₹4,000 from Retailer A -> outstanding ₹3,875.00
    record_payment(
        db_session,
        customer_id=retailer_a.id,
        payment_date=scenario_date,
        amount=Decimal("4000.00"),
        mode="UPI",
        reference="BM-UPI-01",
        notes="Part payment",
        allocations=[],
        admin_user_id=admin.id,
    )
    assert get_customer_outstanding(db_session, retailer_a.id) == Decimal("3875.00")

    # Step 8: Labour ₹1,200 + gas/power ₹600 for the run -> cost per packet (WA + FIFO)
    add_overhead(
        db_session,
        production_run_id=run.id,
        month_key="2026-11",
        category="LABOUR",
        amount=Decimal("1200.00"),
        notes="Run labour",
        user_id=prod_user.id,
    )
    add_overhead(
        db_session,
        production_run_id=run.id,
        month_key="2026-11",
        category="GAS_POWER",
        amount=Decimal("600.00"),
        notes="Gas & power",
        user_id=prod_user.id,
    )
    db_session.commit()

    assert issues_by_item[flour.id].total_cost == Decimal("1725.00")
    assert issues_by_item[oil.id].total_cost == Decimal("1470.00")
    assert issues_by_item[spice.id].total_cost == Decimal("240.00")
    assert issues_by_item[pouch.id].total_cost == Decimal("485.00")
    assert issues_by_item[carton.id].total_cost == Decimal("135.00")

    cost_row = get_all_run_costing(db_session, persist=False)[0]
    assert cost_row.total_overhead == Decimal("1800.00")
    assert cost_row.wa_run_total == Decimal("5855.00")
    assert cost_row.wa_cost_per_packet == Decimal("31.14")
    assert cost_row.margin_per_packet == Decimal("18.86")
    assert cost_row.margin_pct == Decimal("37.7")
    assert cost_row.fifo_run_total == Decimal("5810.00")
    assert cost_row.fifo_cost_per_packet == Decimal("30.90")

    # Step 9: Generate all 7 monthly reports & verify reconciliation
    today_date = date.today()
    d_from = min(scenario_date, today_date)
    d_to = max(scenario_date, today_date)

    r_sales = report_sales_register(db_session, date_from=d_from, date_to=d_to)
    r_gst = report_gst_summary(db_session, date_from=d_from, date_to=d_to)
    r_pur = report_purchase_register(db_session, date_from=d_from, date_to=d_to)
    r_stock = report_stock_summary(db_session, date_from=d_from, date_to=d_to)
    r_ledger = report_stock_ledger(db_session, item_id=flour.id, date_from=d_from, date_to=d_to)
    r_prod = report_production(db_session, date_from=d_from, date_to=d_to)
    r_coll = report_collections_and_ageing(db_session, date_from=d_from, date_to=d_to)

    assert len(r_sales["invoices"]) == 1
    assert r_gst["gstr3b"]["section_3_1_a_net"]["cgst"] == "187.50"
    assert len(r_pur) == 1
    assert any(s["sku_code"] == "RAW-FLOUR" and s["closing_qty"] == "120.0000" for s in r_stock)
    assert r_ledger[-1]["running_balance"] == "120.0000"
    assert r_prod[0]["wa_cost_per_packet"] == "31.14"
    assert r_coll["ageing"][0]["total_outstanding"] == "3875.00"
    assert reconcile_stock_ledger(db_session)["ok"] is True
