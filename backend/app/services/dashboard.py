"""
Owner Executive Dashboard aggregation service.

Why this is designed this way:
Combines today's orders, low-stock alerts, flagged production variances, latest
cost-per-packet per SKU, total receivables outstanding, pending order shortages,
and stock-ledger reconciliation health into one read-only payload.
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.masters import Item, Recipe, Sku
from app.models.production import ProductionIssue, ProductionRun
from app.models.sales import SalesOrder, SalesOrderLine
from app.models.stock import StockBalance
from app.services.costing import get_all_run_costing
from app.services.payments import compute_customer_ageing
from app.services.sales import compute_line_coverage
from app.services.stock import MONEY_QUANT, QTY_QUANT, reconcile_stock_ledger


def _fmt(val: Decimal) -> str:
    return format(val, "f")


def build_owner_dashboard(db: Session, target_date: date) -> dict:
    # 1. Today's orders
    todays_orders_orm = list(
        db.scalars(
            select(SalesOrder)
            .options(joinedload(SalesOrder.customer), joinedload(SalesOrder.lines))
            .where(SalesOrder.order_date == target_date)
            .order_by(SalesOrder.id.desc())
        )
        .unique()
        .all()
    )
    todays_orders = [
        {
            "id": o.id,
            "order_no": o.order_no,
            "customer_name": o.customer.name,
            "status": o.status,
            "total_value": _fmt(
                sum(
                    (
                        (Decimal(l.ordered_qty) * Decimal(l.unit_price)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
                        for l in o.lines
                    ),
                    Decimal("0.00"),
                )
            ),
        }
        for o in todays_orders_orm
    ]

    # 2. Low-stock alerts (available <= reorder_level)
    bal_rows = db.execute(
        select(Item, StockBalance)
        .outerjoin(StockBalance, StockBalance.item_id == Item.id)
        .options(joinedload(Item.base_uom))
        .order_by(Item.id)
    ).all()
    low_stock_alerts = []
    for item, bal in bal_rows:
        on_hand = Decimal(bal.qty_on_hand) if bal else Decimal("0.0000")
        reserved = Decimal(bal.qty_reserved) if bal else Decimal("0.0000")
        available = (on_hand - reserved).quantize(QTY_QUANT)
        if available <= Decimal(item.reorder_level):
            low_stock_alerts.append(
                {
                    "item_id": item.id,
                    "sku_code": item.sku_code,
                    "item_name": item.name,
                    "uom": item.base_uom.code,
                    "qty_available": _fmt(available),
                    "reorder_level": _fmt(item.reorder_level),
                }
            )

    # 3. Variance alerts (flagged yield or flagged issues)
    runs = list(
        db.scalars(
            select(ProductionRun)
            .options(
                joinedload(ProductionRun.sku).joinedload(Sku.finished_item),
                joinedload(ProductionRun.issues).joinedload(ProductionIssue.item),
            )
            .order_by(ProductionRun.run_date.desc(), ProductionRun.id.desc())
            .limit(20)
        )
        .unique()
        .all()
    )
    variance_alerts = []
    for r in runs:
        if r.yield_flagged:
            variance_alerts.append(
                {
                    "run_no": r.run_no,
                    "run_date": r.run_date.isoformat(),
                    "sku_name": r.sku.finished_item.name,
                    "category": "YIELD",
                    "item_name": r.sku.finished_item.name,
                    "variance_pct": _fmt(r.yield_variance_pct),
                }
            )
        for iss in r.issues:
            if iss.is_flagged:
                variance_alerts.append(
                    {
                        "run_no": r.run_no,
                        "run_date": r.run_date.isoformat(),
                        "sku_name": r.sku.finished_item.name,
                        "category": iss.issue_category,
                        "item_name": iss.item.name,
                        "variance_pct": _fmt(iss.variance_pct),
                    }
                )

    # 4. Latest cost per packet per SKU
    cost_summaries = get_all_run_costing(db, persist=False)
    latest_by_sku: dict[str, dict] = {}
    for c in cost_summaries:
        if c.sku_name not in latest_by_sku:
            latest_by_sku[c.sku_name] = {
                "sku_name": c.sku_name,
                "latest_run_no": c.run_no,
                "wa_cost_per_packet": _fmt(c.wa_cost_per_packet),
                "fifo_cost_per_packet": _fmt(c.fifo_cost_per_packet),
                "selling_price": _fmt(c.selling_price),
                "margin_per_packet": _fmt(c.margin_per_packet),
                "margin_pct": _fmt(c.margin_pct),
            }

    # 5. Total outstanding
    ageing = compute_customer_ageing(db, target_date)
    total_outstanding = sum((a.total_outstanding for a in ageing), Decimal("0.00")).quantize(MONEY_QUANT)

    # 6. Pending order shortages
    open_orders = list(
        db.scalars(
            select(SalesOrder)
            .options(
                joinedload(SalesOrder.customer),
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.finished_item),
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.recipe),
            )
            .where(SalesOrder.status.in_(["SUBMITTED", "HOLD", "PARTIAL"]))
            .order_by(SalesOrder.id.asc())
        )
        .unique()
        .all()
    )
    shortages = []
    for o in open_orders:
        for line in o.lines:
            cov = compute_line_coverage(db, line)
            if cov.shortage > Decimal("0"):
                shortages.append(
                    {
                        "order_no": o.order_no,
                        "customer_name": o.customer.name,
                        "sku_name": line.sku.finished_item.name,
                        "ordered_qty": _fmt(line.ordered_qty),
                        "available_qty": _fmt(cov.available),
                        "shortage_qty": _fmt(cov.shortage),
                        "suggested_batches": cov.suggested_batches,
                        "suggestion_text": cov.suggestion_text,
                    }
                )

    return {
        "date": target_date.isoformat(),
        "todays_orders_count": len(todays_orders),
        "todays_orders": todays_orders,
        "low_stock_alerts": low_stock_alerts,
        "variance_alerts": variance_alerts,
        "cost_per_packet_by_sku": list(latest_by_sku.values()),
        "total_outstanding": _fmt(total_outstanding),
        "shortages": shortages,
        "reconciliation": reconcile_stock_ledger(db),
    }
