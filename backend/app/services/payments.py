"""
Payments, Invoice Allocation, Customer Outstanding, and Ageing Buckets service.

Why this is designed this way:
Computes open receivables strictly from posted invoices minus credit notes minus
payment allocations (`outstanding = grand_total - credited - allocated`) so balances
are always derivable and auditable, and computes `0-30`, `31-60`, `61-90`, `90+` day
ageing buckets relative to any `as_of_date`.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.billing import CreditNote, Invoice
from app.models.masters import Party
from app.models.payments import Payment, PaymentAllocation
from app.services.audit import log_audit
from app.services.gst import next_doc_number
from app.services.stock import MONEY_QUANT


@dataclass(frozen=True)
class AllocationInput:
    invoice_id: int
    allocated_amount: Decimal


@dataclass(frozen=True)
class CustomerAgeingRow:
    customer_id: int
    customer_name: str
    total_invoiced: Decimal
    total_credited: Decimal
    total_paid: Decimal
    total_outstanding: Decimal
    bucket_0_30: Decimal
    bucket_31_60: Decimal
    bucket_61_90: Decimal
    bucket_90_plus: Decimal


def get_invoice_outstanding(db: Session, invoice: Invoice) -> Decimal:
    credited = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(CreditNote.total_amount), 0)).where(
                CreditNote.invoice_id == invoice.id
            )
        )
        or 0
    )
    allocated = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), 0)).where(
                PaymentAllocation.invoice_id == invoice.id
            )
        )
        or 0
    )
    outstanding = (Decimal(invoice.grand_total) - credited - allocated).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    return max(Decimal("0.00"), outstanding)


def get_customer_outstanding(db: Session, customer_id: int) -> Decimal:
    invoices = list(db.scalars(select(Invoice).where(Invoice.customer_id == customer_id)).all())
    total = sum((get_invoice_outstanding(db, inv) for inv in invoices), Decimal("0.00"))
    return total.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def record_payment(
    db: Session,
    *,
    customer_id: int,
    payment_date: date,
    amount: Decimal,
    mode: str,
    reference: str,
    notes: str,
    allocations: list[AllocationInput],
    admin_user_id: int,
) -> Payment:
    customer = db.get(Party, customer_id)
    if not customer or customer.party_type != "CUSTOMER":
        raise ValueError("customer_id must reference an existing CUSTOMER party")
    if mode not in {"CASH", "UPI", "NEFT", "CHEQUE"}:
        raise ValueError("mode must be CASH, UPI, NEFT, or CHEQUE")

    amt_dec = Decimal(amount).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if amt_dec <= Decimal("0.00"):
        raise ValueError("Payment amount must be positive")

    pay_no, _ = next_doc_number(db, "PAYMENT", "PAY", payment_date)
    payment = Payment(
        payment_no=pay_no,
        customer_id=customer_id,
        payment_date=payment_date,
        amount=amt_dec,
        mode=mode,
        reference=reference.strip(),
        notes=notes.strip(),
        created_by=admin_user_id,
    )
    db.add(payment)
    db.flush()

    if allocations:
        alloc_sum = Decimal("0.00")
        for alloc_in in allocations:
            inv = db.get(Invoice, alloc_in.invoice_id)
            if not inv or inv.customer_id != customer_id:
                raise ValueError(f"Invoice {alloc_in.invoice_id} does not belong to customer {customer_id}")
            alloc_amt = Decimal(alloc_in.allocated_amount).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            if alloc_amt <= Decimal("0.00"):
                raise ValueError("Allocated amount must be positive")
            inv_out = get_invoice_outstanding(db, inv)
            if alloc_amt > inv_out:
                raise ValueError(
                    f"Allocation ₹{alloc_amt} exceeds invoice {inv.invoice_no} outstanding ₹{inv_out}"
                )
            alloc_sum += alloc_amt
            db.add(
                PaymentAllocation(
                    payment_id=payment.id,
                    invoice_id=inv.id,
                    allocated_amount=alloc_amt,
                )
            )
        if alloc_sum > amt_dec:
            raise ValueError("Total allocated_amount cannot exceed payment amount")
    else:
        # Auto-FIFO allocate to oldest open invoices
        open_invoices = list(
            db.scalars(
                select(Invoice)
                .where(Invoice.customer_id == customer_id)
                .order_by(Invoice.invoice_date.asc(), Invoice.id.asc())
            ).all()
        )
        remaining = amt_dec
        for inv in open_invoices:
            if remaining <= Decimal("0.00"):
                break
            inv_out = get_invoice_outstanding(db, inv)
            if inv_out <= Decimal("0.00"):
                continue
            take = min(remaining, inv_out).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            db.add(
                PaymentAllocation(
                    payment_id=payment.id,
                    invoice_id=inv.id,
                    allocated_amount=take,
                )
            )
            remaining = (remaining - take).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    db.flush()
    log_audit(
        db,
        table_name="payments",
        record_id=payment.id,
        action="RECEIVED",
        user_id=admin_user_id,
        after={
            "payment_no": payment.payment_no,
            "customer_id": customer_id,
            "amount": format(amt_dec, "f"),
            "mode": mode,
        },
    )
    return payment


def compute_customer_ageing(db: Session, as_of_date: date) -> list[CustomerAgeingRow]:
    invoices = list(
        db.scalars(
            select(Invoice)
            .options(joinedload(Invoice.customer), joinedload(Invoice.credit_notes))
            .order_by(Invoice.customer_id.asc(), Invoice.invoice_date.asc())
        )
        .unique()
        .all()
    )
    alloc_by_invoice = dict(
        db.execute(
            select(
                PaymentAllocation.invoice_id,
                func.coalesce(func.sum(PaymentAllocation.allocated_amount), 0),
            ).group_by(PaymentAllocation.invoice_id)
        ).all()
    )

    by_cust: dict[int, dict] = {}
    for inv in invoices:
        entry = by_cust.setdefault(
            inv.customer_id,
            {
                "customer_id": inv.customer_id,
                "customer_name": inv.customer.name,
                "invoiced": Decimal("0.00"),
                "credited": Decimal("0.00"),
                "paid": Decimal("0.00"),
                "outstanding": Decimal("0.00"),
                "b0": Decimal("0.00"),
                "b31": Decimal("0.00"),
                "b61": Decimal("0.00"),
                "b90": Decimal("0.00"),
            },
        )
        grand = Decimal(inv.grand_total)
        credited = sum((Decimal(cn.total_amount) for cn in inv.credit_notes), Decimal("0.00"))
        paid = Decimal(alloc_by_invoice.get(inv.id, 0)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        out = max(Decimal("0.00"), (grand - credited - paid).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))

        entry["invoiced"] += grand
        entry["credited"] += credited
        entry["paid"] += paid
        entry["outstanding"] += out

        if out > Decimal("0.00"):
            age_days = max(0, (as_of_date - inv.invoice_date).days)
            if age_days <= 30:
                entry["b0"] += out
            elif age_days <= 60:
                entry["b31"] += out
            elif age_days <= 90:
                entry["b61"] += out
            else:
                entry["b90"] += out

    return [
        CustomerAgeingRow(
            customer_id=e["customer_id"],
            customer_name=e["customer_name"],
            total_invoiced=e["invoiced"].quantize(MONEY_QUANT),
            total_credited=e["credited"].quantize(MONEY_QUANT),
            total_paid=e["paid"].quantize(MONEY_QUANT),
            total_outstanding=e["outstanding"].quantize(MONEY_QUANT),
            bucket_0_30=e["b0"].quantize(MONEY_QUANT),
            bucket_31_60=e["b31"].quantize(MONEY_QUANT),
            bucket_61_90=e["b61"].quantize(MONEY_QUANT),
            bucket_90_plus=e["b90"].quantize(MONEY_QUANT),
        )
        for e in by_cust.values()
    ]
