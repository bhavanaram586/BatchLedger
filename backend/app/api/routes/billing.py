"""
Billing, PDF, FEFO Dispatch, Credit Note, and Audit Log API routes.

Why this is designed this way:
Restricts invoice posting, credit note issuance, and FEFO dispatch to `admin`,
exposes read-only invoice/dispatch/audit history to `auditor` and `owner`, and
provides no PUT/DELETE endpoints on posted invoices so ledger immutability is
enforced at the API surface.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_db, require_roles
from app.models.auth import User
from app.models.billing import AuditLog, CreditNote, Dispatch, Invoice
from app.schemas.billing import (
    AuditLogOut,
    CreditNoteCreateRequest,
    CreditNoteOut,
    DispatchCreateRequest,
    DispatchOut,
    InvoiceCreateRequest,
    InvoiceOut,
)
from app.services.dispatch import dispatch_order
from app.services.gst import issue_credit_note, post_invoice_for_order
from app.services.pdf import build_invoice_html, build_whatsapp_share_url, render_invoice_pdf
from app.services.stock import InsufficientStockError
from app.services.stretch import generate_einvoice_json_mock

router = APIRouter(prefix="/billing", tags=["billing"])


def _invoice_query():
    return select(Invoice).options(
        joinedload(Invoice.customer),
        joinedload(Invoice.lines),
        joinedload(Invoice.credit_notes),
    )


def _serialize_invoice(inv: Invoice, request: Request) -> InvoiceOut:
    out = InvoiceOut.model_validate(inv)
    pdf_url = f"{str(request.base_url).rstrip('/')}/api/billing/invoices/{inv.id}/pdf"
    out.whatsapp_url = build_whatsapp_share_url(inv, pdf_url)
    return out


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> list[InvoiceOut]:
    invoices = list(db.scalars(_invoice_query().order_by(Invoice.id.desc())).unique().all())
    return [_serialize_invoice(inv, request) for inv in invoices]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> InvoiceOut:
    inv = db.scalar(_invoice_query().where(Invoice.id == invoice_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return _serialize_invoice(inv, request)


@router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: InvoiceCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> InvoiceOut:
    try:
        inv = post_invoice_for_order(
            db,
            order_id=payload.order_id,
            invoice_date=payload.invoice_date,
            admin_user_id=current_user.id,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    loaded = db.scalar(_invoice_query().where(Invoice.id == inv.id))
    return _serialize_invoice(loaded, request)  # type: ignore[arg-type]


@router.get("/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> Response:
    inv = db.scalar(_invoice_query().where(Invoice.id == invoice_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    pdf_bytes = render_invoice_pdf(inv)
    filename = inv.invoice_no.replace("/", "_") + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/invoices/{invoice_id}/html")
def view_invoice_html(
    invoice_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> Response:
    inv = db.scalar(_invoice_query().where(Invoice.id == invoice_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return Response(content=build_invoice_html(inv), media_type="text/html")


@router.get("/invoices/{invoice_id}/einvoice-json")
def get_einvoice_json(
    invoice_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> dict:
    inv = db.scalar(_invoice_query().where(Invoice.id == invoice_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return generate_einvoice_json_mock(inv)


@router.post("/credit-notes", response_model=CreditNoteOut, status_code=status.HTTP_201_CREATED)
def create_credit_note(
    payload: CreditNoteCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> CreditNote:
    try:
        cn = issue_credit_note(
            db,
            invoice_id=payload.invoice_id,
            credit_date=payload.credit_date,
            reason=payload.reason,
            proportion=payload.proportion,
            restock_fg=payload.restock_fg,
            admin_user_id=current_user.id,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(cn)
    return cn


@router.get("/dispatches", response_model=list[DispatchOut])
def list_dispatches(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "production", "auditor", "owner")),
) -> list[Dispatch]:
    stmt = select(Dispatch).options(joinedload(Dispatch.lines)).order_by(Dispatch.id.desc())
    return list(db.scalars(stmt).unique().all())


@router.post("/dispatches", response_model=DispatchOut, status_code=status.HTTP_201_CREATED)
def create_dispatch(
    payload: DispatchCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> Dispatch:
    try:
        dsp = dispatch_order(
            db,
            order_id=payload.order_id,
            dispatch_date=payload.dispatch_date,
            vehicle_notes=payload.vehicle_notes,
            admin_user_id=current_user.id,
        )
        db.commit()
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return db.scalar(
        select(Dispatch).options(joinedload(Dispatch.lines)).where(Dispatch.id == dsp.id)
    )  # type: ignore[return-value]


@router.get("/audit-log", response_model=list[AuditLogOut])
def list_audit_log(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "auditor", "owner")),
) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(200)).all())
