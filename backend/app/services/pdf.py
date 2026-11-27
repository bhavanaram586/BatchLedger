"""
HTML-to-PDF rendering service powered by WeasyPrint.

Why this is designed this way:
Builds clean semantic HTML tax invoices and reports from domain objects and renders
to PDF via WeasyPrint (`HTML(string=...).write_pdf()`), keeping layout separate from
GST math in `gst.py`.
"""

import html
from urllib.parse import quote

from app.core.config import get_settings
from app.models.billing import Invoice


def build_invoice_html(invoice: Invoice) -> str:
    settings = get_settings()
    rows_html = []
    for idx, line in enumerate(invoice.lines, start=1):
        rows_html.append(
            f"""
            <tr>
              <td>{idx}</td>
              <td>{html.escape(line.item_name)}</td>
              <td>{html.escape(line.hsn_code)}</td>
              <td class="num">{line.qty}</td>
              <td class="num">{line.unit_price}</td>
              <td class="num">{line.taxable_value}</td>
              <td class="num">{line.gst_rate}%</td>
              <td class="num">{line.cgst}</td>
              <td class="num">{line.sgst}</td>
              <td class="num">{line.igst}</td>
              <td class="num"><strong>{line.line_total}</strong></td>
            </tr>
            """
        )

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{ font-family: Arial, sans-serif; font-size: 11px; color: #1c1917; margin: 24px; }}
  h1 {{ font-size: 18px; margin: 0 0 4px; color: #78350f; }}
  .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #78350f; padding-bottom: 8px; margin-bottom: 12px; }}
  .box {{ border: 1px solid #d6d3d1; padding: 8px; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
  th, td {{ border: 1px solid #d6d3d1; padding: 5px; text-align: left; }}
  th {{ background: #fef3c7; }}
  .num {{ text-align: right; }}
  .totals {{ margin-top: 12px; width: 45%; margin-left: auto; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1>TAX INVOICE — {html.escape(settings.APP_NAME)}</h1>
      <div><strong>{html.escape(settings.SELLER_NAME)}</strong></div>
      <div>{html.escape(settings.SELLER_ADDRESS)}</div>
      <div>GSTIN: {html.escape(invoice.seller_gstin)} | State: {html.escape(invoice.seller_state_name)} ({html.escape(invoice.seller_state_code)})</div>
    </div>
    <div style="text-align:right;">
      <div><strong>Invoice No:</strong> {html.escape(invoice.invoice_no)}</div>
      <div><strong>Date:</strong> {invoice.invoice_date}</div>
      <div><strong>FY:</strong> {html.escape(invoice.fy_label)}</div>
      <div><strong>Status:</strong> {html.escape(invoice.status)}</div>
    </div>
  </div>
  <div class="box">
    <strong>Bill To:</strong> {html.escape(invoice.customer.name)}<br/>
    GSTIN: {html.escape(invoice.buyer_gstin or "Unregistered")} |
    Place of Supply: {html.escape(invoice.place_of_supply_name)} ({html.escape(invoice.place_of_supply_code)})
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th><th>Description</th><th>HSN</th><th class="num">Qty</th><th class="num">Rate</th>
        <th class="num">Taxable</th><th class="num">GST</th><th class="num">CGST</th>
        <th class="num">SGST</th><th class="num">IGST</th><th class="num">Total</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
  <table class="totals">
    <tr><th>Taxable Value</th><td class="num">₹{invoice.taxable_value}</td></tr>
    <tr><th>CGST</th><td class="num">₹{invoice.cgst_total}</td></tr>
    <tr><th>SGST</th><td class="num">₹{invoice.sgst_total}</td></tr>
    <tr><th>IGST</th><td class="num">₹{invoice.igst_total}</td></tr>
    <tr><th>Grand Total</th><td class="num"><strong>₹{invoice.grand_total}</strong></td></tr>
  </table>
  <p><strong>Amount in Words:</strong> {html.escape(invoice.amount_in_words)}</p>
</body>
</html>"""


def _minimal_text_pdf_fallback(title: str, lines: list[str]) -> bytes:
    """Pure-Python PDF 1.4 fallback when GTK/Pango native libs are absent on Windows."""
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    y = 760
    ops = [f"BT /F1 12 Tf 40 {y} Td ({_esc(title)}) Tj ET"]
    for line in lines:
        y -= 16
        if y < 40:
            break
        ops.append(f"BT /F1 10 Tf 40 {y} Td ({_esc(line)}) Tj ET")
    stream = "\n".join(ops).encode("latin-1", errors="replace")

    objs: list[bytes] = []
    objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objs.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
    objs.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
    )
    objs.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objs.append(
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
        + stream
        + b"\nendstream endobj\n"
    )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(pdf)


def render_html_to_pdf(html_str: str, fallback_title: str = "BatchLedger Document", fallback_lines: list[str] | None = None) -> bytes:
    try:
        from weasyprint import HTML

        return HTML(string=html_str).write_pdf()
    except OSError:
        # Windows hosts without GTK3/Pango use pure-Python fallback; Docker Linux uses WeasyPrint.
        return _minimal_text_pdf_fallback(fallback_title, fallback_lines or ["BatchLedger PDF"])


def render_invoice_pdf(invoice: Invoice) -> bytes:
    fallback_lines = [
        f"Invoice No: {invoice.invoice_no} | Date: {invoice.invoice_date}",
        f"Customer: {invoice.customer.name} (POS: {invoice.place_of_supply_name} {invoice.place_of_supply_code})",
        f"Taxable: Rs {invoice.taxable_value} | CGST: Rs {invoice.cgst_total} | SGST: Rs {invoice.sgst_total} | IGST: Rs {invoice.igst_total}",
        f"Grand Total: Rs {invoice.grand_total}",
        f"Amount in Words: {invoice.amount_in_words}",
    ]
    return render_html_to_pdf(
        build_invoice_html(invoice),
        fallback_title=f"TAX INVOICE - {invoice.invoice_no}",
        fallback_lines=fallback_lines,
    )


def build_whatsapp_share_url(invoice: Invoice, pdf_url: str) -> str:
    msg = (
        f"Tax Invoice {invoice.invoice_no} from BatchLedger\n"
        f"Customer: {invoice.customer.name}\n"
        f"Amount: Rs {invoice.grand_total}\n"
        f"PDF: {pdf_url}"
    )
    return f"https://wa.me/?text={quote(msg)}"
