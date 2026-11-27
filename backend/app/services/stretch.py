"""
Stretch features service:
1. Production planning from pending/short orders
2. TallyPrime Sales Voucher XML export
3. GST E-Invoice (NIC schema v1.1) JSON mock generator

Why this is designed this way:
Kept isolated in a dedicated `stretch.py` module so core ledger, costing, and GST
services remain clean and minimal while stretch capabilities compose them read-only.
"""

import hashlib
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.billing import Invoice
from app.models.masters import Item, Recipe, RecipeLine, Sku
from app.models.sales import SalesOrder, SalesOrderLine
from app.models.stock import StockBalance
from app.services.bom import expected_packets_per_batch
from app.services.stock import MONEY_QUANT, QTY_QUANT


def build_production_plan(db: Session) -> dict:
    open_orders = list(
        db.scalars(
            select(SalesOrder)
            .options(
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.finished_item),
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.pouch_item)
                .joinedload(Item.base_uom),
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.carton_item)
                .joinedload(Item.base_uom),
                joinedload(SalesOrder.lines)
                .joinedload(SalesOrderLine.sku)
                .joinedload(Sku.recipe)
                .joinedload(Recipe.lines)
                .joinedload(RecipeLine.item)
                .joinedload(Item.base_uom),
            )
            .where(SalesOrder.status.in_(["SUBMITTED", "HOLD", "PARTIAL"]))
        )
        .unique()
        .all()
    )

    pending_by_sku: dict[int, dict] = {}
    for o in open_orders:
        for l in o.lines:
            pending = (Decimal(l.ordered_qty) - Decimal(l.approved_qty)).quantize(QTY_QUANT)
            if pending <= Decimal("0"):
                continue
            entry = pending_by_sku.setdefault(
                l.sku_id,
                {"sku": l.sku, "pending_qty": Decimal("0.0000")},
            )
            entry["pending_qty"] += pending

    sku_plans = []
    material_needs: dict[int, dict] = {}

    for entry in pending_by_sku.values():
        sku: Sku = entry["sku"]
        pending_qty: Decimal = entry["pending_qty"]
        bal = db.get(StockBalance, sku.finished_item_id)
        available = (
            (Decimal(bal.qty_on_hand) - Decimal(bal.qty_reserved)).quantize(QTY_QUANT)
            if bal
            else Decimal("0.0000")
        )
        net_shortage = max(Decimal("0.0000"), (pending_qty - available).quantize(QTY_QUANT))
        per_batch = expected_packets_per_batch(sku.recipe.output_qty_kg, sku.pack_size_g)
        batches_needed = (
            int((net_shortage / per_batch).to_integral_value(rounding=ROUND_CEILING))
            if net_shortage > Decimal("0")
            else 0
        )

        sku_plans.append(
            {
                "sku_id": sku.id,
                "sku_name": sku.finished_item.name,
                "pending_order_qty": format(pending_qty, "f"),
                "available_fg_qty": format(available, "f"),
                "net_shortage_qty": format(net_shortage, "f"),
                "expected_packets_per_batch": format(per_batch, "f"),
                "recommended_batches": batches_needed,
            }
        )

        if batches_needed > 0:
            for r_line in sku.recipe.lines:
                req = (Decimal(r_line.qty_per_batch) * Decimal(batches_needed)).quantize(QTY_QUANT)
                m = material_needs.setdefault(
                    r_line.item_id,
                    {"item": r_line.item, "required_qty": Decimal("0.0000")},
                )
                m["required_qty"] += req

            pouch_req = net_shortage
            mp = material_needs.setdefault(
                sku.pouch_item_id,
                {"item": sku.pouch_item, "required_qty": Decimal("0.0000")},
            )
            mp["required_qty"] += pouch_req

            carton_req = (net_shortage / Decimal(sku.packets_per_carton)).to_integral_value(
                rounding=ROUND_CEILING
            )
            mc = material_needs.setdefault(
                sku.carton_item_id,
                {"item": sku.carton_item, "required_qty": Decimal("0.0000")},
            )
            mc["required_qty"] += carton_req

    materials_out = []
    for m in material_needs.values():
        item: Item = m["item"]
        bal = db.get(StockBalance, item.id)
        on_hand = Decimal(bal.qty_on_hand) if bal else Decimal("0.0000")
        short = max(Decimal("0.0000"), (m["required_qty"] - on_hand).quantize(QTY_QUANT))
        materials_out.append(
            {
                "item_id": item.id,
                "item_name": item.name,
                "uom": item.base_uom.code,
                "required_qty": format(m["required_qty"], "f"),
                "on_hand_qty": format(on_hand, "f"),
                "purchase_shortfall_qty": format(short, "f"),
            }
        )

    return {"sku_plans": sku_plans, "material_requirements": materials_out}


def generate_tally_sales_xml(
    db: Session, *, date_from: date | None = None, date_to: date | None = None
) -> bytes:
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.lines))
        .order_by(Invoice.invoice_date.asc(), Invoice.id.asc())
    )
    if date_from:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    invoices = list(db.scalars(stmt).unique().all())

    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    req_desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(req_desc, "REPORTNAME").text = "Vouchers"
    req_data = ET.SubElement(import_data, "REQUESTDATA")

    for inv in invoices:
        tmsg = ET.SubElement(req_data, "TALLYMESSAGE")
        vch = ET.SubElement(tmsg, "VOUCHER", VCHTYPE="Sales", ACTION="Create")
        ET.SubElement(vch, "DATE").text = inv.invoice_date.strftime("%Y%m%d")
        ET.SubElement(vch, "VOUCHERNUMBER").text = inv.invoice_no
        ET.SubElement(vch, "PARTYLEDGERNAME").text = inv.customer.name
        ET.SubElement(vch, "PARTYGSTIN").text = inv.buyer_gstin

        def _add_ledger(name: str, amount: Decimal, is_deemed_positive: str) -> None:
            entry = ET.SubElement(vch, "ALLLEDGERENTRIES.LIST")
            ET.SubElement(entry, "LEDGERNAME").text = name
            ET.SubElement(entry, "ISDEEMEDPOSITIVE").text = is_deemed_positive
            ET.SubElement(entry, "AMOUNT").text = format(amount, "f")

        _add_ledger(inv.customer.name, -Decimal(inv.grand_total), "Yes")
        _add_ledger("Sales Accounts", Decimal(inv.taxable_value), "No")
        if Decimal(inv.cgst_total) > 0:
            _add_ledger("Output CGST", Decimal(inv.cgst_total), "No")
        if Decimal(inv.sgst_total) > 0:
            _add_ledger("Output SGST", Decimal(inv.sgst_total), "No")
        if Decimal(inv.igst_total) > 0:
            _add_ledger("Output IGST", Decimal(inv.igst_total), "No")

    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def generate_einvoice_json_mock(invoice: Invoice) -> dict:
    settings = get_settings()
    irn_seed = f"{invoice.seller_gstin}|{invoice.fy_label}|{invoice.invoice_no}"
    irn = hashlib.sha256(irn_seed.encode("utf-8")).hexdigest()

    return {
        "Version": "1.1",
        "Irn": irn,
        "AckNo": f"1126{invoice.id:011d}",
        "AckDt": f"{invoice.invoice_date.isoformat()} 16:00:00",
        "TranDtls": {
            "TaxSch": "GST",
            "SupTyp": "B2B",
            "RegRev": "N",
        },
        "DocDtls": {
            "Typ": "INV",
            "No": invoice.invoice_no,
            "Dt": invoice.invoice_date.strftime("%d/%m/%Y"),
        },
        "SellerDtls": {
            "Gstin": invoice.seller_gstin,
            "LglNm": settings.SELLER_NAME,
            "Addr1": settings.SELLER_ADDRESS,
            "Loc": "Tiruchirappalli",
            "Pin": 620015,
            "Stcd": invoice.seller_state_code,
        },
        "BuyerDtls": {
            "Gstin": invoice.buyer_gstin or "URP",
            "LglNm": invoice.customer.name,
            "Pos": invoice.place_of_supply_code,
            "Addr1": invoice.customer.address or invoice.place_of_supply_name,
            "Stcd": invoice.place_of_supply_code,
        },
        "ItemList": [
            {
                "SlNo": str(idx),
                "PrdDesc": line.item_name,
                "IsServc": "N",
                "HsnCd": line.hsn_code,
                "Qty": format(line.qty, "f"),
                "Unit": "PAC",
                "UnitPrice": format(line.unit_price, "f"),
                "TotAmt": format(line.taxable_value, "f"),
                "AssAmt": format(line.taxable_value, "f"),
                "GstRt": format(line.gst_rate, "f"),
                "CgstAmt": format(line.cgst, "f"),
                "SgstAmt": format(line.sgst, "f"),
                "IgstAmt": format(line.igst, "f"),
                "TotItemVal": format(line.line_total, "f"),
            }
            for idx, line in enumerate(invoice.lines, start=1)
        ],
        "ValDtls": {
            "AssVal": format(invoice.taxable_value, "f"),
            "CgstVal": format(invoice.cgst_total, "f"),
            "SgstVal": format(invoice.sgst_total, "f"),
            "IgstVal": format(invoice.igst_total, "f"),
            "TotInvVal": format(invoice.grand_total, "f"),
        },
        "MockNotice": "Simulated NIC IRP JSON v1.1 for demo/evaluation; not transmitted to GSTN.",
    }
