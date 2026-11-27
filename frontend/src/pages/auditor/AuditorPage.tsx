import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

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
    try {
      const q = queryParams(activeTab === "stock-ledger");
      const res = await apiFetch<any>(`/reports/${activeTab}${q}`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report");
    }
  }

  useEffect(() => {
    void loadItems();
  }, []);

  useEffect(() => {
    void loadReport(tab);
  }, [tab, dateFrom, dateTo, selectedItemId]);

  function exportHref(format: "xlsx" | "csv" | "pdf"): string {
    const params = new URLSearchParams({ format });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (tab === "stock-ledger") params.set("item_id", String(selectedItemId));
    return `/api/reports/${tab}/export?${params.toString()}`;
  }

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <div className="card">
        <div className="grid-row" style={{ alignItems: "end" }}>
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
            <a href={exportHref("xlsx")} target="_blank" rel="noreferrer">
              <button type="button">Export Excel</button>
            </a>
            <a href={exportHref("csv")} target="_blank" rel="noreferrer">
              <button type="button" className="secondary">
                Export CSV
              </button>
            </a>
            <a href={exportHref("pdf")} target="_blank" rel="noreferrer">
              <button type="button" className="secondary">
                Export PDF
              </button>
            </a>
            <a
              href={`/api/reports/tally-xml${queryParams()}`}
              target="_blank"
              rel="noreferrer"
            >
              <button type="button" className="secondary">
                Tally XML
              </button>
            </a>
          </div>
        </div>
      </div>

      <div className="tabs">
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
          <button key={key} className={tab === key ? "" : "secondary"} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </div>

      {error && <div className="card error">{error}</div>}

      {data && tab === "sales" && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Sales Register</h2>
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
                  <td>₹{r.taxable_value}</td>
                  <td>
                    ₹{r.cgst} / ₹{r.sgst} / ₹{r.igst}
                  </td>
                  <td>₹{r.grand_total}</td>
                  <td>{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "gst" && (
        <div style={{ display: "grid", gap: "1rem" }}>
          <div className="card">
            <h2 style={{ marginTop: 0 }}>GSTR-3B Section 3.1(a) Summary</h2>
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
                  <td>₹{data.gstr3b.section_3_1_a_gross.taxable_value}</td>
                  <td>₹{data.gstr3b.section_3_1_a_gross.igst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_gross.cgst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_gross.sgst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_gross.total_tax}</td>
                </tr>
                <tr>
                  <td>
                    <strong>Net 3.1(a) (after Credit Notes)</strong>
                  </td>
                  <td>₹{data.gstr3b.section_3_1_a_net.taxable_value}</td>
                  <td>₹{data.gstr3b.section_3_1_a_net.igst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_net.cgst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_net.sgst}</td>
                  <td>₹{data.gstr3b.section_3_1_a_net.total_tax}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="card">
            <h2 style={{ marginTop: 0 }}>GSTR-1 HSN Summary</h2>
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
                    <td>{h.total_qty}</td>
                    <td>₹{h.taxable_value}</td>
                    <td>₹{h.total_tax}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {data && tab === "purchases" && Array.isArray(data) && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Purchase Register</h2>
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
                  <td>
                    {r.qty} {r.uom}
                  </td>
                  <td>
                    {r.base_qty} {r.base_uom}
                  </td>
                  <td>₹{r.unit_rate}</td>
                  <td>₹{r.line_total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "stock-summary" && Array.isArray(data) && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Stock Summary</h2>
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
                  <td>{r.opening_qty}</td>
                  <td>{r.receipts_qty}</td>
                  <td>{r.issues_qty}</td>
                  <td>
                    <strong>
                      {r.closing_qty} {r.uom}
                    </strong>
                  </td>
                  <td>₹{r.avg_rate}</td>
                  <td>₹{r.closing_value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "stock-ledger" && Array.isArray(data) && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Item Stock Ledger</h2>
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
                  <td>{r.qty_in}</td>
                  <td>{r.qty_out}</td>
                  <td>₹{r.unit_cost}</td>
                  <td>
                    <strong>{r.running_balance}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "production" && Array.isArray(data) && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Production &amp; Costing Report</h2>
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
                  <td>
                    {r.good_packets} / {r.expected_packets}
                  </td>
                  <td>{r.yield_variance_pct}%</td>
                  <td>{r.damaged_pouches}</td>
                  <td>{r.flagged_issues}</td>
                  <td>
                    ₹{r.wa_cost_per_packet} / ₹{r.fifo_cost_per_packet}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "collections" && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Customer Ageing &amp; Collections</h2>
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
                  <td>₹{a.total_invoiced}</td>
                  <td>₹{a.total_credited}</td>
                  <td>₹{a.total_paid}</td>
                  <td>
                    <strong>₹{a.total_outstanding}</strong>
                  </td>
                  <td>₹{a.bucket_0_30}</td>
                  <td>₹{a.bucket_31_60}</td>
                  <td>₹{a.bucket_61_90}</td>
                  <td>₹{a.bucket_90_plus}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function AuditorPage() {
  const { user, logout } = useAuth();
  return (
    <>
      <header className="topbar">
        <h1>BatchLedger — External Auditor (Read-Only)</h1>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <span className="badge">{user?.role.name}</span>
          <span>{user?.full_name}</span>
          <button className="secondary" onClick={() => void logout()}>
            Logout
          </button>
        </div>
      </header>
      <main className="container">
        <ReportsWorkspace />
      </main>
    </>
  );
}
