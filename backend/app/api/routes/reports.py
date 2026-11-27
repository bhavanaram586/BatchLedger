"""
Read-only Reports and Excel/CSV/PDF Export API routes.

Why this is designed this way:
Exposes strictly GET endpoints across all 7 statutory/operational reports for
`auditor`, `owner`, and `admin`, with uniform `xlsx|csv|pdf` export handling via
`exports.py`.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.services.exports import export_csv, export_excel, export_pdf
from app.services.stretch import generate_tally_sales_xml
from app.services.reports import (
    report_collections_and_ageing,
    report_gst_summary,
    report_production,
    report_purchase_register,
    report_sales_register,
    report_stock_ledger,
    report_stock_summary,
)

router = APIRouter(prefix="/reports", tags=["reports"])

REPORT_ROLES = ("auditor", "owner", "admin")


@router.get("/sales")
def get_sales_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> dict:
    return report_sales_register(db, date_from=date_from, date_to=date_to)


@router.get("/gst")
def get_gst_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> dict:
    return report_gst_summary(db, date_from=date_from, date_to=date_to)


@router.get("/purchases")
def get_purchases_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> list[dict]:
    return report_purchase_register(db, date_from=date_from, date_to=date_to)


@router.get("/stock-summary")
def get_stock_summary_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    item_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES, "production")),
) -> list[dict]:
    return report_stock_summary(db, date_from=date_from, date_to=date_to, item_type=item_type)


@router.get("/stock-ledger")
def get_stock_ledger_report(
    item_id: int,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES, "production")),
) -> list[dict]:
    try:
        return report_stock_ledger(db, item_id=item_id, date_from=date_from, date_to=date_to)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/production")
def get_production_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES, "production")),
) -> list[dict]:
    return report_production(db, date_from=date_from, date_to=date_to)


@router.get("/collections")
def get_collections_report(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> dict:
    return report_collections_and_ageing(db, date_from=date_from, date_to=date_to)


@router.get("/tally-xml")
def export_tally_xml(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> Response:
    xml_bytes = generate_tally_sales_xml(db, date_from=date_from, date_to=date_to)
    return Response(
        content=xml_bytes,
        media_type="application/xml",
        headers={"Content-Disposition": 'attachment; filename="tally_sales_vouchers.xml"'},
    )


def _extract_table(
    db: Session,
    report_name: str,
    date_from: date | None,
    date_to: date | None,
    item_id: int | None,
) -> tuple[str, list[str], list[list]]:
    if report_name == "sales":
        data = report_sales_register(db, date_from=date_from, date_to=date_to)["invoices"]
        headers = ["Invoice No", "Date", "Customer", "GSTIN", "POS", "Taxable", "CGST", "SGST", "IGST", "Total", "Status"]
        rows = [[r["invoice_no"], r["invoice_date"], r["customer_name"], r["buyer_gstin"], r["place_of_supply"], r["taxable_value"], r["cgst"], r["sgst"], r["igst"], r["grand_total"], r["status"]] for r in data]
        return "Sales Register", headers, rows
    if report_name == "gst":
        data = report_gst_summary(db, date_from=date_from, date_to=date_to)["gstr1"]["b2b"]
        headers = ["GSTIN", "Receiver", "Invoice No", "Date", "POS", "Taxable", "CGST", "SGST", "IGST", "Invoice Value"]
        rows = [[r["gstin"], r["receiver_name"], r["invoice_no"], r["invoice_date"], r["place_of_supply"], r["taxable_value"], r["cgst"], r["sgst"], r["igst"], r["invoice_value"]] for r in data]
        return "GSTR-1 B2B Summary", headers, rows
    if report_name == "purchases":
        data = report_purchase_register(db, date_from=date_from, date_to=date_to)
        headers = ["GRN No", "Date", "Supplier", "GSTIN", "Item", "Qty", "UoM", "Base Qty", "Base UoM", "Rate", "Total"]
        rows = [[r["grn_no"], r["purchase_date"], r["supplier_name"], r["supplier_gstin"], r["item_name"], r["qty"], r["uom"], r["base_qty"], r["base_uom"], r["unit_rate"], r["line_total"]] for r in data]
        return "Purchase Register", headers, rows
    if report_name == "stock-summary":
        data = report_stock_summary(db, date_from=date_from, date_to=date_to)
        headers = ["SKU", "Item", "Type", "UoM", "Opening", "Receipts", "Issues", "Closing", "Avg Rate", "Closing Value"]
        rows = [[r["sku_code"], r["item_name"], r["item_type"], r["uom"], r["opening_qty"], r["receipts_qty"], r["issues_qty"], r["closing_qty"], r["avg_rate"], r["closing_value"]] for r in data]
        return "Stock Summary", headers, rows
    if report_name == "stock-ledger":
        if item_id is None:
            raise HTTPException(status_code=400, detail="item_id is required for stock-ledger export")
        data = report_stock_ledger(db, item_id=item_id, date_from=date_from, date_to=date_to)
        headers = ["Date", "Type", "Source", "Batch", "In", "Out", "Unit Cost", "Value", "Running Balance", "Notes"]
        rows = [[r["date"], r["movement_type"], r["source_doc"], r["batch_no"], r["qty_in"], r["qty_out"], r["unit_cost"], r["value"], r["running_balance"], r["notes"]] for r in data]
        return f"Stock Ledger Item {item_id}", headers, rows
    if report_name == "production":
        data = report_production(db, date_from=date_from, date_to=date_to)
        headers = ["Run No", "Date", "SKU", "Good", "Expected", "Yield Var %", "Damaged", "Flags", "WA Cost/Pkt", "FIFO Cost/Pkt", "WA Total"]
        rows = [[r["run_no"], r["run_date"], r["sku_name"], r["good_packets"], r["expected_packets"], r["yield_variance_pct"], r["damaged_pouches"], r["flagged_issues"], r["wa_cost_per_packet"], r["fifo_cost_per_packet"], r["wa_run_total"]] for r in data]
        return "Production & Costing Report", headers, rows
    if report_name == "collections":
        data = report_collections_and_ageing(db, date_from=date_from, date_to=date_to)["ageing"]
        headers = ["Customer", "Invoiced", "Credited", "Paid", "Outstanding", "0-30d", "31-60d", "61-90d", "90+d"]
        rows = [[r["customer_name"], r["total_invoiced"], r["total_credited"], r["total_paid"], r["total_outstanding"], r["bucket_0_30"], r["bucket_31_60"], r["bucket_61_90"], r["bucket_90_plus"]] for r in data]
        return "Collections & Ageing", headers, rows
    raise HTTPException(status_code=404, detail=f"Unknown report '{report_name}'")


@router.get("/{report_name}/export")
def export_report(
    report_name: str,
    format: str = Query(pattern="^(xlsx|csv|pdf)$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    item_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*REPORT_ROLES)),
) -> Response:
    title, headers, rows = _extract_table(db, report_name, date_from, date_to, item_id)
    if format == "csv":
        content = export_csv(headers, rows)
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{report_name}.csv"'},
        )
    if format == "xlsx":
        content = export_excel(title, headers, rows)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{report_name}.xlsx"'},
        )
    content = export_pdf(title, headers, rows)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{report_name}.pdf"'},
    )
