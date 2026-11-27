"""
GST Billing, Indian FY Document Sequencing, Amount-in-Words, and Credit Note service.

Why this is designed this way:
1. Computes CGST+SGST (intra-state Tamil Nadu code '33') vs IGST (inter-state)
   per line using `Decimal` and `ROUND_HALF_UP` to 2 decimal places.
2. Allocates `INV/<FY>/<SEQ>` and `CN/<FY>/<SEQ>` numbers under a `SELECT ... FOR UPDATE`
   row lock on `doc_sequences` where Indian FY runs April 1 to March 31.
3. Keeps posted invoices immutable; cancellations/adjustments happen only through
   `CreditNote` entries logged in `audit_log`.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.billing import CreditNote, DocSequence, Invoice, InvoiceLine
from app.models.masters import Sku
from app.models.sales import SalesOrder, SalesOrderLine
from app.services.audit import log_audit
from app.services.stock import MONEY_QUANT, QTY_QUANT, record_movement

_ONES = [
    "",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
    "Seventeen",
    "Eighteen",
    "Nineteen",
]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return f"{_TENS[t]} {_ONES[o]}".strip()


def _three_digits(n: int) -> str:
    h, rem = divmod(n, 100)
    parts: list[str] = []
    if h:
        parts.append(f"{_ONES[h]} Hundred")
    if rem:
        parts.append(_two_digits(rem))
    return " ".join(parts)


def _int_to_indian_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts: list[str] = []
    crore, rem = divmod(n, 10_000_000)
    lakh, rem = divmod(rem, 100_000)
    thousand, rem = divmod(rem, 1_000)
    if crore:
        parts.append(f"{_int_to_indian_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digits(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digits(thousand)} Thousand")
    if rem:
        parts.append(_three_digits(rem))
    return " ".join(parts)


def amount_in_words_inr(amount: Decimal) -> str:
    amt = Decimal(amount).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    rupees = int(amt)
    paise = int(((amt - Decimal(rupees)) * Decimal("100")).quantize(Decimal("1")))
    words = f"Rupees {_int_to_indian_words(rupees)}"
    if paise:
        words += f" and {_two_digits(paise)} Paise"
    return f"{words} Only"


def get_fy_label(doc_date: date) -> str:
    start_year = doc_date.year if doc_date.month >= 4 else doc_date.year - 1
    end_short = str(start_year + 1)[-2:]
    return f"{start_year}-{end_short}"


def next_doc_number(db: Session, doc_type: str, prefix: str, doc_date: date) -> tuple[str, str]:
    fy_label = get_fy_label(doc_date)
    seq_row = db.scalar(
        select(DocSequence)
        .where(DocSequence.doc_type == doc_type, DocSequence.fy_label == fy_label)
        .with_for_update()
    )
    if not seq_row:
        seq_row = DocSequence(doc_type=doc_type, fy_label=fy_label, last_seq=0)
        db.add(seq_row)
        db.flush()
    seq_row.last_seq += 1
    db.flush()
    return f"{prefix}/{fy_label}/{seq_row.last_seq:04d}", fy_label


@dataclass(frozen=True)
class LineTaxBreakdown:
    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    line_total: Decimal


def compute_line_tax(
    *,
    qty: Decimal,
    unit_price: Decimal,
    gst_rate: Decimal,
    seller_state_code: str,
    buyer_state_code: str,
) -> LineTaxBreakdown:
    taxable = (Decimal(qty) * Decimal(unit_price)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    rate = Decimal(gst_rate)
    if seller_state_code == buyer_state_code:
        half_rate = rate / Decimal("2")
        cgst = ((taxable * half_rate) / Decimal("100")).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        sgst = ((taxable * half_rate) / Decimal("100")).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        igst = Decimal("0.00")
    else:
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = ((taxable * rate) / Decimal("100")).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    line_total = (taxable + cgst + sgst + igst).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    return LineTaxBreakdown(
        taxable_value=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        line_total=line_total,
    )


def post_invoice_for_order(
    db: Session,
    *,
    order_id: int,
    invoice_date: date,
    admin_user_id: int,
) -> Invoice:
    order = db.scalar(
        select(SalesOrder)
        .options(
            joinedload(SalesOrder.customer),
            joinedload(SalesOrder.lines).joinedload(SalesOrderLine.sku).joinedload(Sku.finished_item),
        )
        .where(SalesOrder.id == order_id)
    )
    if not order:
        raise ValueError(f"Unknown order_id={order_id}")
    if order.status not in {"APPROVED", "PARTIAL"}:
        raise ValueError(f"Order {order.order_no} must be APPROVED or PARTIAL to invoice (current: {order.status})")
    existing_inv = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
    if existing_inv:
        raise ValueError(f"Order {order.order_no} already has invoice {existing_inv.invoice_no}")

    settings = get_settings()
    invoice_no, fy_label = next_doc_number(db, "INVOICE", "INV", invoice_date)

    taxable_sum = Decimal("0.00")
    cgst_sum = Decimal("0.00")
    sgst_sum = Decimal("0.00")
    igst_sum = Decimal("0.00")
    grand_sum = Decimal("0.00")

    inv_lines: list[InvoiceLine] = []
    for o_line in order.lines:
        qty = Decimal(o_line.approved_qty).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        if qty <= Decimal("0"):
            continue
        item = o_line.sku.finished_item
        tax = compute_line_tax(
            qty=qty,
            unit_price=o_line.unit_price,
            gst_rate=item.gst_rate,
            seller_state_code=settings.SELLER_STATE_CODE,
            buyer_state_code=order.customer.state_code,
        )
        taxable_sum += tax.taxable_value
        cgst_sum += tax.cgst
        sgst_sum += tax.sgst
        igst_sum += tax.igst
        grand_sum += tax.line_total
        inv_lines.append(
            InvoiceLine(
                sku_id=o_line.sku_id,
                item_name=item.name,
                hsn_code=item.hsn_code,
                qty=qty,
                unit_price=o_line.unit_price,
                taxable_value=tax.taxable_value,
                gst_rate=item.gst_rate,
                cgst=tax.cgst,
                sgst=tax.sgst,
                igst=tax.igst,
                line_total=tax.line_total,
            )
        )

    if not inv_lines:
        raise ValueError("Order has no approved quantities to invoice")

    invoice = Invoice(
        invoice_no=invoice_no,
        fy_label=fy_label,
        order_id=order.id,
        customer_id=order.customer_id,
        invoice_date=invoice_date,
        seller_gstin=settings.SELLER_GSTIN,
        seller_state_code=settings.SELLER_STATE_CODE,
        seller_state_name=settings.SELLER_STATE_NAME,
        buyer_gstin=order.customer.gstin,
        place_of_supply_code=order.customer.state_code,
        place_of_supply_name=order.customer.state_name,
        taxable_value=taxable_sum.quantize(MONEY_QUANT),
        cgst_total=cgst_sum.quantize(MONEY_QUANT),
        sgst_total=sgst_sum.quantize(MONEY_QUANT),
        igst_total=igst_sum.quantize(MONEY_QUANT),
        grand_total=grand_sum.quantize(MONEY_QUANT),
        amount_in_words=amount_in_words_inr(grand_sum),
        status="POSTED",
        created_by=admin_user_id,
        lines=inv_lines,
    )
    db.add(invoice)
    order.status = "INVOICED"
    db.flush()

    log_audit(
        db,
        table_name="invoices",
        record_id=invoice.id,
        action="POSTED",
        user_id=admin_user_id,
        after={
            "invoice_no": invoice.invoice_no,
            "order_no": order.order_no,
            "grand_total": format(invoice.grand_total, "f"),
        },
    )
    return invoice


def issue_credit_note(
    db: Session,
    *,
    invoice_id: int,
    credit_date: date,
    reason: str,
    proportion: Decimal,
    restock_fg: bool,
    admin_user_id: int,
) -> CreditNote:
    invoice = db.scalar(
        select(Invoice)
        .options(
            joinedload(Invoice.lines).joinedload(InvoiceLine.sku),
            joinedload(Invoice.credit_notes),
        )
        .where(Invoice.id == invoice_id)
    )
    if not invoice:
        raise ValueError(f"Unknown invoice_id={invoice_id}")
    if not reason.strip():
        raise ValueError("Credit note reason is required")
    prop = Decimal(proportion)
    if prop <= Decimal("0") or prop > Decimal("1"):
        raise ValueError("proportion must be > 0 and <= 1")

    already_credited = sum(Decimal(cn.total_amount) for cn in invoice.credit_notes)
    taxable = (Decimal(invoice.taxable_value) * prop).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    cgst = (Decimal(invoice.cgst_total) * prop).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    sgst = (Decimal(invoice.sgst_total) * prop).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    igst = (Decimal(invoice.igst_total) * prop).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    total = (taxable + cgst + sgst + igst).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    if already_credited + total > Decimal(invoice.grand_total):
        raise ValueError("Credit notes cannot exceed invoice grand_total")

    cn_no, fy_label = next_doc_number(db, "CREDIT_NOTE", "CN", credit_date)
    cn = CreditNote(
        credit_note_no=cn_no,
        fy_label=fy_label,
        invoice_id=invoice.id,
        credit_date=credit_date,
        reason=reason.strip(),
        taxable_value=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        total_amount=total,
        restock_fg=restock_fg,
        created_by=admin_user_id,
    )
    db.add(cn)
    db.flush()

    if restock_fg:
        for line in invoice.lines:
            ret_qty = (Decimal(line.qty) * prop).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
            if ret_qty > Decimal("0"):
                record_movement(
                    db,
                    item_id=line.sku.finished_item_id,
                    qty_delta=ret_qty,
                    movement_type="CREDIT_RETURN",
                    source_doc_type="CREDIT_NOTE",
                    source_doc_id=cn.id,
                    user_id=admin_user_id,
                    notes=f"Return against {cn.credit_note_no}",
                )

    old_status = invoice.status
    new_credited = already_credited + total
    invoice.status = "CREDITED" if new_credited >= Decimal(invoice.grand_total) else "PARTIALLY_CREDITED"
    db.flush()

    log_audit(
        db,
        table_name="credit_notes",
        record_id=cn.id,
        action="ISSUED",
        user_id=admin_user_id,
        before={"invoice_status": old_status},
        after={
            "credit_note_no": cn.credit_note_no,
            "invoice_no": invoice.invoice_no,
            "total_amount": format(cn.total_amount, "f"),
            "invoice_status": invoice.status,
            "reason": cn.reason,
        },
    )
    return cn
