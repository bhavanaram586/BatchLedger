import React, { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "../../api/client";
import { AppHeader } from "../../components/AppHeader";
import { formatError, formatINR, formatQty, formatRate, statusBadgeClass } from "../../utils/format";

type ReportTab =
  | "sales"
  | "gst"
  | "purchases"
  | "stock-summary"
  | "stock-ledger"
  | "production"
  | "collections";

export function ReportsWorkspace() {
  const [tab, setTab] = useState<ReportTab>("sales");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [items, setItems] = useState<{ id: number; name: string }[]>([]);
  const [selectedItemId, setSelectedItemId] = useState<number>(1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function queryParams(includeItem = false): string {
    const params = new URLSearchParams();
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (includeItem) params.set("item_id", String(selectedItemId));
    const q = params.toString();
    return q ? `?${q}` : "";
  }

  async function loadItems() {
    try {
      const list = await apiFetch<{ id: number; name: string }[]>("/masters/items");
      setItems(list);
      if (list.length > 0) setSelectedItemId(list[0].id);
    } catch {
      // handled on report load
    }
  }

  async function loadReport(activeTab: ReportTab) {
    setError(null);
    setData(null);
    setLoading(true);
    try {
      const q = queryParams(activeTab === "stock-ledger");
      const res = await apiFetch<any>(`/reports/${activeTab}${q}`);
      setData(res);
    } catch (err) {
      setError(formatError(err, "Failed to load report"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadItems();
  }, []);

  useEffect(() => {
    void loadReport(tab);
  }, [tab, dateFrom, dateTo, selectedItemId]);

  function exportPath(format: "xlsx" | "csv" | "pdf"): string {
    const params = new URLSearchParams({ format });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (tab === "stock-ledger") params.set("item_id", String(selectedItemId));
    return `/reports/${tab}/export?${params.toString()}`;
  }

  async function handleDownload(path: string, fallbackFilename: string) {
    setError(null);
    try {
      await downloadApiFile(path, fallbackFilename);
    } catch (err) {
      setError(formatError(err, "Failed to export file"));
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="grid-row" style={{ alignItems: "end", marginBottom: 0 }}>
          <label>
            From Date
            <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </label>
          <label>
            To Date
            <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </label>
          {tab === "stock-ledger" && (
            <label>
              Item
              <select
                value={selectedItemId}
                onChange={(e) => setSelectedItemId(Number(e.target.value))}
              >
                {items.map((it) => (
                  <option key={it.id} value={it.id}>
                    {it.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn-sm"
              onClick={() => void handleDownload(exportPath("xlsx"), `${tab}.xlsx`)}
            >
              Export Excel
            </button>
            <button
              type="button"
              className="secondary btn-sm"
              onClick={() => void handleDownload(exportPath("csv"), `${tab}.csv`)}
            >
              Export CSV
            </button>
            <button
              type="button"
              className="secondary btn-sm"
              onClick={() => void handleDownload(exportPath("pdf"), `${tab}.pdf`)}
            >
              Export PDF
            </button>
            <button
              type="button"
              className="secondary btn-sm"
              onClick={() =>
                void handleDownload(`/reports/tally-xml${queryParams()}`, "tally_sales_vouchers.xml")
              }
            >
              Tally XML
            </button>
          </div>
        </div>
      </div>

      <div className="tabs" style={{ marginBottom: 0 }}>
        {(
          [
            ["sales", "1. Sales Register"],
            ["gst", "2. GSTR-1 / 3B"],
            ["purchases", "3. Purchase Register"],
            ["stock-summary", "4. Stock Summary"],
            ["stock-ledger", "5. Stock Ledger"],
            ["production", "6. Production & Costing"],
            ["collections", "7. Collections & Ageing"],
          ] as [ReportTab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            className={tab === key ? "" : "secondary"}
            onClick={() => {
              if (key !== tab) {
                setData(null);
                setLoading(true);
                setTab(key);
              }
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {loading && <div className="card loading-state">Loading report...</div>}

      {!loading && data && tab === "sales" && (
        <div className="card">
          <h2>Sales Register</h2>
          {(data.invoices || []).length === 0 ? (
            <div className="empty-state">No invoices in this date range.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Invoice #</th>
                    <th>Date</th>
                    <th>Customer</th>
                    <th>POS</th>
                    <th>Taxable</th>
                    <th>CGST / SGST / IGST</th>
                    <th>Total</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.invoices || []).map((r: any) => (
                    <tr key={r.invoice_no}>
                      <td>{r.invoice_no}</td>
                      <td>{r.invoice_date}</td>
                      <td>{r.customer_name}</td>
                      <td>{r.place_of_supply}</td>
                      <td className="num">{formatINR(r.taxable_value)}</td>
                      <td className="num">
                        {formatINR(r.cgst)} / {formatINR(r.sgst)} / {formatINR(r.igst)}
                      </td>
                      <td className="num">
                        <strong>{formatINR(r.grand_total)}</strong>
                      </td>
                      <td>
                        <span className={statusBadgeClass(r.status)}>{r.status}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!loading && data && tab === "gst" && data.gstr3b && data.gstr1 && (
        <div className="stack">
          <div className="card">
            <h2>GSTR-3B Section 3.1(a) Summary</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Basis</th>
                    <th>Taxable</th>
                    <th>IGST</th>
                    <th>CGST</th>
                    <th>SGST</th>
                    <th>Total Tax</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Gross Outward</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_gross.taxable_value)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_gross.igst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_gross.cgst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_gross.sgst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_gross.total_tax)}</td>
                  </tr>
                  <tr>
                    <td>
                      <strong>Net 3.1(a) (after Credit Notes)</strong>
                    </td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_net.taxable_value)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_net.igst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_net.cgst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_net.sgst)}</td>
                    <td className="num">{formatINR(data.gstr3b.section_3_1_a_net.total_tax)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>GSTR-1 HSN Summary</h2>
            {(data.gstr1.hsn_summary || []).length === 0 ? (
              <div className="empty-state">No HSN entries in this period.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>HSN</th>
                      <th>Description</th>
                      <th>UQC</th>
                      <th>Qty</th>
                      <th>Taxable</th>
                      <th>Total Tax</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data.gstr1.hsn_summary || []).map((h: any) => (
                      <tr key={h.hsn_code}>
                        <td>{h.hsn_code}</td>
                        <td>{h.description}</td>
                        <td>{h.uqc}</td>
                        <td className="num">{formatQty(h.total_qty)}</td>
                        <td className="num">{formatINR(h.taxable_value)}</td>
                        <td className="num">{formatINR(h.total_tax)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {!loading && data && tab === "purchases" && Array.isArray(data) && (
        <div className="card">
          <h2>Purchase Register</h2>
          {data.length === 0 ? (
            <div className="empty-state">No purchases in this date range.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>GRN #</th>
                    <th>Date</th>
                    <th>Supplier</th>
                    <th>Item</th>
                    <th>Qty</th>
                    <th>Base Qty</th>
                    <th>Rate</th>
                    <th>Total</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((r: any, idx: number) => (
                    <tr key={idx}>
                      <td>{r.grn_no}</td>
                      <td>{r.purchase_date}</td>
                      <td>{r.supplier_name}</td>
                      <td>{r.item_name}</td>
                      <td className="num">{formatQty(r.qty, r.uom)}</td>
                      <td className="num">{formatQty(r.base_qty, r.base_uom)}</td>
                      <td className="num">{formatRate(r.unit_rate)}</td>
                      <td className="num">{formatINR(r.line_total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!loading && data && tab === "stock-summary" && Array.isArray(data) && (
        <div className="card">
          <h2>Stock Summary</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Type</th>
                  <th>Opening</th>
                  <th>Receipts</th>
                  <th>Issues</th>
                  <th>Closing</th>
                  <th>Avg Rate</th>
                  <th>Value</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r: any) => (
                  <tr key={r.item_id}>
                    <td>{r.item_name}</td>
                    <td>{r.item_type}</td>
                    <td className="num">{formatQty(r.opening_qty, r.uom)}</td>
                    <td className="num">{formatQty(r.receipts_qty, r.uom)}</td>
                    <td className="num">{formatQty(r.issues_qty, r.uom)}</td>
                    <td className="num">
                      <strong>{formatQty(r.closing_qty, r.uom)}</strong>
                    </td>
                    <td className="num">{formatRate(r.avg_rate)}</td>
                    <td className="num">{formatINR(r.closing_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {!loading && data && tab === "stock-ledger" && Array.isArray(data) && (
        <div className="card">
          <h2>Item Stock Ledger</h2>
          {data.length === 0 ? (
            <div className="empty-state">No movements for this item in range.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Doc</th>
                    <th>Batch</th>
                    <th>In</th>
                    <th>Out</th>
                    <th>Unit Cost</th>
                    <th>Running Bal</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((r: any) => (
                    <tr key={r.id}>
                      <td>{r.date}</td>
                      <td>{r.movement_type}</td>
                      <td>{r.source_doc}</td>
                      <td>{r.batch_no || "-"}</td>
                      <td className="num">{formatQty(r.qty_in)}</td>
                      <td className="num">{formatQty(r.qty_out)}</td>
                      <td className="num">{formatRate(r.unit_cost)}</td>
                      <td className="num">
                        <strong>{formatQty(r.running_balance)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!loading && data && tab === "production" && Array.isArray(data) && (
        <div className="card">
          <h2>Production &amp; Costing Report</h2>
          {data.length === 0 ? (
            <div className="empty-state">No production runs in this date range.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Run #</th>
                    <th>Date</th>
                    <th>SKU</th>
                    <th>Good / Exp</th>
                    <th>Yield Var</th>
                    <th>Damaged</th>
                    <th>Flags</th>
                    <th>WA / FIFO Cost/Pkt</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((r: any) => (
                    <tr key={r.run_no}>
                      <td>{r.run_no}</td>
                      <td>{r.run_date}</td>
                      <td>{r.sku_name}</td>
                      <td className="num">
                        {formatQty(r.good_packets)} / {formatQty(r.expected_packets, "pkt")}
                      </td>
                      <td>
                        <span className={`num ${r.yield_flagged ? "badge badge-danger" : "badge badge-ok"}`}>
                          {r.yield_variance_pct}%
                        </span>
                      </td>
                      <td className="num">{formatQty(r.damaged_pouches, "pcs")}</td>
                      <td>{r.flagged_issues}</td>
                      <td className="num">
                        {formatINR(r.wa_cost_per_packet)} / {formatINR(r.fifo_cost_per_packet)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {!loading && data && tab === "collections" && Array.isArray(data.ageing) && (
        <div className="card">
          <h2>Customer Ageing &amp; Collections</h2>
          {(data.ageing || []).length === 0 ? (
            <div className="empty-state">No customer receivables or collections yet.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th>Invoiced</th>
                    <th>Credited</th>
                    <th>Paid</th>
                    <th>Outstanding</th>
                    <th>0–30d</th>
                    <th>31–60d</th>
                    <th>61–90d</th>
                    <th>90+d</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.ageing || []).map((a: any) => (
                    <tr key={a.customer_name}>
                      <td>{a.customer_name}</td>
                      <td className="num">{formatINR(a.total_invoiced)}</td>
                      <td className="num">{formatINR(a.total_credited)}</td>
                      <td className="num">{formatINR(a.total_paid)}</td>
                      <td className="num">
                        <strong>{formatINR(a.total_outstanding)}</strong>
                      </td>
                      <td className="num">{formatINR(a.bucket_0_30)}</td>
                      <td className="num">{formatINR(a.bucket_31_60)}</td>
                      <td className="num">{formatINR(a.bucket_61_90)}</td>
                      <td className="num">{formatINR(a.bucket_90_plus)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function AuditorPage() {
  return (
    <>
      <AppHeader subtitle="External Auditor (Read-Only)" />
      <main className="container">
        <ReportsWorkspace />
      </main>
    </>
  );
}
