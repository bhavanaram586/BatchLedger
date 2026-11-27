"""
Reporting Service covering all 7 statutory, stock, production, and receivable reports.

Why this is designed this way:
Computes all 7 reports directly from normalized ledger/transaction tables using
`Decimal` arithmetic with date-range filtering (`date_from`, `date_to`), avoiding N+1
queries and producing structured dicts ready for both JSON responses and Excel/CSV/PDF
export adapters.
"""

from datetime import date, datetime, time, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.billing import CreditNote, Invoice, InvoiceLine
from app.models.masters import Item, Sku
from app.models.payments import Payment
from app.models.production import ProductionIssue, ProductionOutput, ProductionRun
from app.models.stock import Purchase, PurchaseLine, StockMovement
from app.services.costing import get_all_run_costing
from app.services.payments import compute_customer_ageing
from app.services.stock import COST_QUANT, MONEY_QUANT, QTY_QUANT


def _fmt(val: Decimal) -> str:
    return format(val, "f")


def _in_range(d: date, date_from: date | None, date_to: date | None) -> bool:
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def report_sales_register(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> dict:
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.lines).joinedload(InvoiceLine.sku))
        .order_by(Invoice.invoice_date.asc(), Invoice.id.asc())
    )
    if date_from:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    invoices = list(db.scalars(stmt).unique().all())

    rows = []
    by_customer: dict[str, dict] = {}
    by_product: dict[str, dict] = {}
    for inv in invoices:
        rows.append(
            {
                "invoice_no": inv.invoice_no,
                "invoice_date": inv.invoice_date.isoformat(),
                "customer_name": inv.customer.name,
                "buyer_gstin": inv.buyer_gstin,
                "place_of_supply": f"{inv.place_of_supply_name} ({inv.place_of_supply_code})",
                "taxable_value": _fmt(inv.taxable_value),
                "cgst": _fmt(inv.cgst_total),
                "sgst": _fmt(inv.sgst_total),
                "igst": _fmt(inv.igst_total),
                "grand_total": _fmt(inv.grand_total),
                "status": inv.status,
            }
        )
        c_entry = by_customer.setdefault(
            inv.customer.name,
            {"customer_name": inv.customer.name, "invoices": 0, "taxable": Decimal("0.00"), "total": Decimal("0.00")},
        )
        c_entry["invoices"] += 1
        c_entry["taxable"] += Decimal(inv.taxable_value)
        c_entry["total"] += Decimal(inv.grand_total)

        for l in inv.lines:
            p_entry = by_product.setdefault(
                l.item_name,
                {"item_name": l.item_name, "qty": Decimal("0.0000"), "taxable": Decimal("0.00"), "total": Decimal("0.00")},
            )
            p_entry["qty"] += Decimal(l.qty)
            p_entry["taxable"] += Decimal(l.taxable_value)
            p_entry["total"] += Decimal(l.line_total)

    return {
        "invoices": rows,
        "customer_wise": [
            {
                "customer_name": v["customer_name"],
                "invoices": v["invoices"],
                "taxable_value": _fmt(v["taxable"].quantize(MONEY_QUANT)),
                "grand_total": _fmt(v["total"].quantize(MONEY_QUANT)),
            }
            for v in by_customer.values()
        ],
        "product_wise": [
            {
                "item_name": v["item_name"],
                "qty": _fmt(v["qty"].quantize(QTY_QUANT)),
                "taxable_value": _fmt(v["taxable"].quantize(MONEY_QUANT)),
                "grand_total": _fmt(v["total"].quantize(MONEY_QUANT)),
            }
            for v in by_product.values()
        ],
    }


def report_gst_summary(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> dict:
    inv_stmt = (
        select(Invoice)
        .options(
            joinedload(Invoice.customer),
            joinedload(Invoice.lines).joinedload(InvoiceLine.sku).joinedload(Sku.finished_item).joinedload(Item.base_uom),
        )
        .order_by(Invoice.invoice_date.asc(), Invoice.id.asc())
    )
    if date_from:
        inv_stmt = inv_stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        inv_stmt = inv_stmt.where(Invoice.invoice_date <= date_to)
    invoices = list(db.scalars(inv_stmt).unique().all())

    cn_stmt = select(CreditNote).order_by(CreditNote.credit_date.asc())
    if date_from:
        cn_stmt = cn_stmt.where(CreditNote.credit_date >= date_from)
    if date_to:
        cn_stmt = cn_stmt.where(CreditNote.credit_date <= date_to)
    credit_notes = list(db.scalars(cn_stmt).all())

    b2b_rows = []
    hsn_map: dict[str, dict] = {}
    out_taxable = Decimal("0.00")
    out_cgst = Decimal("0.00")
    out_sgst = Decimal("0.00")
    out_igst = Decimal("0.00")

    for inv in invoices:
        if inv.buyer_gstin:
            b2b_rows.append(
                {
                    "gstin": inv.buyer_gstin,
                    "receiver_name": inv.customer.name,
                    "invoice_no": inv.invoice_no,
                    "invoice_date": inv.invoice_date.isoformat(),
                    "place_of_supply": f"{inv.place_of_supply_code}-{inv.place_of_supply_name}",
                    "taxable_value": _fmt(inv.taxable_value),
                    "cgst": _fmt(inv.cgst_total),
                    "sgst": _fmt(inv.sgst_total),
                    "igst": _fmt(inv.igst_total),
                    "invoice_value": _fmt(inv.grand_total),
                }
            )
        out_taxable += Decimal(inv.taxable_value)
        out_cgst += Decimal(inv.cgst_total)
        out_sgst += Decimal(inv.sgst_total)
        out_igst += Decimal(inv.igst_total)

        for l in inv.lines:
            hsn_key = l.hsn_code or "NA"
            uqc = l.sku.finished_item.base_uom.code.upper()
            h = hsn_map.setdefault(
                hsn_key,
                {
                    "hsn_code": hsn_key,
                    "description": l.item_name,
                    "uqc": uqc,
                    "qty": Decimal("0.0000"),
                    "taxable": Decimal("0.00"),
                    "cgst": Decimal("0.00"),
                    "sgst": Decimal("0.00"),
                    "igst": Decimal("0.00"),
                },
            )
            h["qty"] += Decimal(l.qty)
            h["taxable"] += Decimal(l.taxable_value)
            h["cgst"] += Decimal(l.cgst)
            h["sgst"] += Decimal(l.sgst)
            h["igst"] += Decimal(l.igst)

    cn_taxable = sum((Decimal(c.taxable_value) for c in credit_notes), Decimal("0.00"))
    cn_cgst = sum((Decimal(c.cgst) for c in credit_notes), Decimal("0.00"))
    cn_sgst = sum((Decimal(c.sgst) for c in credit_notes), Decimal("0.00"))
    cn_igst = sum((Decimal(c.igst) for c in credit_notes), Decimal("0.00"))

    net_taxable = (out_taxable - cn_taxable).quantize(MONEY_QUANT)
    net_cgst = (out_cgst - cn_cgst).quantize(MONEY_QUANT)
    net_sgst = (out_sgst - cn_sgst).quantize(MONEY_QUANT)
    net_igst = (out_igst - cn_igst).quantize(MONEY_QUANT)

    return {
        "gstr1": {
            "b2b": b2b_rows,
            "hsn_summary": [
                {
                    "hsn_code": v["hsn_code"],
                    "description": v["description"],
                    "uqc": v["uqc"],
                    "total_qty": _fmt(v["qty"].quantize(QTY_QUANT)),
                    "taxable_value": _fmt(v["taxable"].quantize(MONEY_QUANT)),
                    "cgst": _fmt(v["cgst"].quantize(MONEY_QUANT)),
                    "sgst": _fmt(v["sgst"].quantize(MONEY_QUANT)),
                    "igst": _fmt(v["igst"].quantize(MONEY_QUANT)),
                    "total_tax": _fmt((v["cgst"] + v["sgst"] + v["igst"]).quantize(MONEY_QUANT)),
                }
                for v in hsn_map.values()
            ],
        },
        "gstr3b": {
            "section_3_1_a_gross": {
                "taxable_value": _fmt(out_taxable.quantize(MONEY_QUANT)),
                "igst": _fmt(out_igst.quantize(MONEY_QUANT)),
                "cgst": _fmt(out_cgst.quantize(MONEY_QUANT)),
                "sgst": _fmt(out_sgst.quantize(MONEY_QUANT)),
                "total_tax": _fmt((out_igst + out_cgst + out_sgst).quantize(MONEY_QUANT)),
            },
            "credit_notes_reduction": {
                "taxable_value": _fmt(cn_taxable.quantize(MONEY_QUANT)),
                "igst": _fmt(cn_igst.quantize(MONEY_QUANT)),
                "cgst": _fmt(cn_cgst.quantize(MONEY_QUANT)),
                "sgst": _fmt(cn_sgst.quantize(MONEY_QUANT)),
            },
            "section_3_1_a_net": {
                "taxable_value": _fmt(net_taxable),
                "igst": _fmt(net_igst),
                "cgst": _fmt(net_cgst),
                "sgst": _fmt(net_sgst),
                "total_tax": _fmt((net_igst + net_cgst + net_sgst).quantize(MONEY_QUANT)),
            },
        },
    }


def report_purchase_register(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> list[dict]:
    stmt = (
        select(Purchase)
        .options(
            joinedload(Purchase.supplier),
            joinedload(Purchase.lines).joinedload(PurchaseLine.item).joinedload(Item.base_uom),
            joinedload(Purchase.lines).joinedload(PurchaseLine.uom),
        )
        .order_by(Purchase.purchase_date.asc(), Purchase.id.asc())
    )
    if date_from:
        stmt = stmt.where(Purchase.purchase_date >= date_from)
    if date_to:
        stmt = stmt.where(Purchase.purchase_date <= date_to)
    purchases = list(db.scalars(stmt).unique().all())

    rows = []
    for p in purchases:
        for l in p.lines:
            rows.append(
                {
                    "grn_no": p.grn_no,
                    "purchase_date": p.purchase_date.isoformat(),
                    "supplier_name": p.supplier.name,
                    "supplier_gstin": p.supplier.gstin,
                    "item_name": l.item.name,
                    "qty": _fmt(l.qty),
                    "uom": l.uom.code,
                    "base_qty": _fmt(l.base_qty),
                    "base_uom": l.item.base_uom.code,
                    "unit_rate": _fmt(l.unit_rate),
                    "line_total": _fmt(l.line_total),
                }
            )
    return rows


def report_stock_summary(
    db: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    item_type: str | None = None,
) -> list[dict]:
    items_stmt = select(Item).options(joinedload(Item.base_uom)).order_by(Item.id)
    if item_type:
        items_stmt = items_stmt.where(Item.item_type == item_type)
    items = list(db.scalars(items_stmt).all())

    movs = list(
        db.scalars(
            select(StockMovement).order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
        ).all()
    )
    movs_by_item: dict[int, list[StockMovement]] = {}
    for m in movs:
        movs_by_item.setdefault(m.item_id, []).append(m)

    rows = []
    for item in items:
        opening_qty = Decimal("0.0000")
        receipts_qty = Decimal("0.0000")
        issues_qty = Decimal("0.0000")
        closing_qty = Decimal("0.0000")
        closing_val = Decimal("0.00")

        for m in movs_by_item.get(item.id, []):
            m_date = m.created_at.date()
            if date_to and m_date > date_to:
                continue
            q = Decimal(m.qty)
            v = Decimal(m.value)
            closing_qty += q
            closing_val += v

            if (date_from and m_date < date_from) or m.movement_type == "OPENING":
                opening_qty += q
            else:
                if q > Decimal("0"):
                    receipts_qty += q
                else:
                    issues_qty += abs(q)

        closing_qty = closing_qty.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        closing_val = max(Decimal("0.00"), closing_val.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))
        avg_rate = (
            (closing_val / closing_qty).quantize(COST_QUANT, rounding=ROUND_HALF_UP)
            if closing_qty > Decimal("0")
            else Decimal("0.000000")
        )
        rows.append(
            {
                "item_id": item.id,
                "sku_code": item.sku_code,
                "item_name": item.name,
                "item_type": item.item_type,
                "uom": item.base_uom.code,
                "opening_qty": _fmt(opening_qty.quantize(QTY_QUANT)),
                "receipts_qty": _fmt(receipts_qty.quantize(QTY_QUANT)),
                "issues_qty": _fmt(issues_qty.quantize(QTY_QUANT)),
                "closing_qty": _fmt(closing_qty),
                "avg_rate": _fmt(avg_rate),
                "closing_value": _fmt(closing_val),
            }
        )
    return rows


def report_stock_ledger(
    db: Session, *, item_id: int, date_from: date | None = None, date_to: date | None = None
) -> list[dict]:
    item = db.get(Item, item_id)
    if not item:
        raise ValueError(f"Unknown item_id={item_id}")

    movs = list(
        db.scalars(
            select(StockMovement)
            .where(StockMovement.item_id == item_id)
            .order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
        ).all()
    )
    running = Decimal("0.0000")
    rows = []
    for m in movs:
        m_date = m.created_at.date()
        q = Decimal(m.qty)
        running = (running + q).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        if not _in_range(m_date, date_from, date_to):
            continue
        rows.append(
            {
                "id": m.id,
                "date": m_date.isoformat(),
                "movement_type": m.movement_type,
                "source_doc": f"{m.source_doc_type}#{m.source_doc_id}",
                "batch_no": m.batch_no or "",
                "qty_in": _fmt(q if q > Decimal("0") else Decimal("0.0000")),
                "qty_out": _fmt(abs(q) if q < Decimal("0") else Decimal("0.0000")),
                "unit_cost": _fmt(m.unit_cost),
                "value": _fmt(m.value),
                "running_balance": _fmt(running),
                "notes": m.notes,
            }
        )
    return rows


def report_production(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> list[dict]:
    cost_by_run = {c.run_id: c for c in get_all_run_costing(db, persist=False)}
    stmt = (
        select(ProductionRun)
        .options(
            joinedload(ProductionRun.sku).joinedload(Sku.finished_item),
            joinedload(ProductionRun.issues).joinedload(ProductionIssue.item),
            joinedload(ProductionRun.output).joinedload(ProductionOutput.batch),
        )
        .order_by(ProductionRun.run_date.asc(), ProductionRun.id.asc())
    )
    if date_from:
        stmt = stmt.where(ProductionRun.run_date >= date_from)
    if date_to:
        stmt = stmt.where(ProductionRun.run_date <= date_to)
    runs = list(db.scalars(stmt).unique().all())

    rows = []
    for r in runs:
        c = cost_by_run.get(r.id)
        flagged_items = [
            f"{iss.item.name} ({iss.variance_pct}%)"
            for iss in r.issues
            if iss.is_flagged
        ]
        rows.append(
            {
                "run_no": r.run_no,
                "run_date": r.run_date.isoformat(),
                "sku_name": r.sku.finished_item.name,
                "batches": _fmt(r.batches_count),
                "expected_packets": _fmt(r.expected_packets),
                "good_packets": _fmt(r.good_packets),
                "yield_variance_pct": _fmt(r.yield_variance_pct),
                "yield_flagged": r.yield_flagged,
                "damaged_pouches": _fmt(r.output.damaged_pouches) if r.output else "0.0000",
                "cartons_used": _fmt(r.output.cartons_used) if r.output else "0.0000",
                "flagged_issues": ", ".join(flagged_items) if flagged_items else "None",
                "wa_cost_per_packet": _fmt(c.wa_cost_per_packet) if c else _fmt(r.cost_per_packet),
                "fifo_cost_per_packet": _fmt(c.fifo_cost_per_packet) if c else "0.00",
                "wa_run_total": _fmt(c.wa_run_total) if c else _fmt(r.total_cost),
                "margin_per_packet": _fmt(c.margin_per_packet) if c else "0.00",
                "issues": [
                    {
                        "item_name": iss.item.name,
                        "category": iss.issue_category,
                        "planned_qty": _fmt(iss.planned_qty),
                        "actual_qty": _fmt(iss.actual_qty),
                        "variance_pct": _fmt(iss.variance_pct),
                        "is_flagged": iss.is_flagged,
                    }
                    for iss in r.issues
                ],
            }
        )
    return rows


def report_collections_and_ageing(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> dict:
    stmt = (
        select(Payment)
        .options(joinedload(Payment.customer))
        .order_by(Payment.payment_date.asc(), Payment.id.asc())
    )
    if date_from:
        stmt = stmt.where(Payment.payment_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.payment_date <= date_to)
    payments = list(db.scalars(stmt).unique().all())

    as_of = date_to or date.today()
    ageing_rows = compute_customer_ageing(db, as_of)

    return {
        "collections": [
            {
                "payment_no": p.payment_no,
                "payment_date": p.payment_date.isoformat(),
                "customer_name": p.customer.name,
                "mode": p.mode,
                "reference": p.reference,
                "amount": _fmt(p.amount),
            }
            for p in payments
        ],
        "ageing": [
            {
                "customer_name": a.customer_name,
                "total_invoiced": _fmt(a.total_invoiced),
                "total_credited": _fmt(a.total_credited),
                "total_paid": _fmt(a.total_paid),
                "total_outstanding": _fmt(a.total_outstanding),
                "bucket_0_30": _fmt(a.bucket_0_30),
                "bucket_31_60": _fmt(a.bucket_31_60),
                "bucket_61_90": _fmt(a.bucket_61_90),
                "bucket_90_plus": _fmt(a.bucket_90_plus),
            }
            for a in ageing_rows
        ],
    }
