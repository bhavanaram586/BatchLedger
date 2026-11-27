"""
Tabular Report Export service (CSV, Excel `.xlsx` via openpyxl, and PDF).

Why this is designed this way:
Provides one uniform adapter from report tables `(headers, rows)` to CSV, styled
Excel workbooks (`openpyxl`), and PDF (`render_html_to_pdf`), so all 7 auditor reports
share consistent formatting without duplicating export code per report.
"""

import csv
import html
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.services.pdf import render_html_to_pdf


def export_csv(headers: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_excel(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]

    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(headers)

    header_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=3, column=col_idx)
        cell.font = Font(bold=True)
        cell.fill = header_fill

    for row in rows:
        ws.append(row)

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max((len(str(c.value or "")) for c in col_cells), default=10)
        ws.column_dimensions[ws.cell(row=3, column=col_idx).column_letter].width = min(
            max(max_len + 3, 12), 42
        )

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_pdf(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    trs = []
    for row in rows:
        tds = "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row)
        trs.append(f"<tr>{tds}</tr>")
    html_doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" />
<style>
  body {{ font-family: Arial, sans-serif; font-size: 10px; margin: 18px; }}
  h1 {{ font-size: 15px; color: #78350f; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ border: 1px solid #d6d3d1; padding: 4px; text-align: left; }}
  th {{ background: #fef3c7; }}
</style></head>
<body>
  <h1>{html.escape(title)}</h1>
  <table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>
</body></html>"""
    fallback_lines = [" | ".join(str(h) for h in headers)] + [
        " | ".join(str(c) for c in r) for r in rows[:35]
    ]
    return render_html_to_pdf(html_doc, fallback_title=title, fallback_lines=fallback_lines)
