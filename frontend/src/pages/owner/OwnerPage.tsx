import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { AppHeader } from "../../components/AppHeader";
import { formatError, formatINR, formatQty } from "../../utils/format";
import { ReportsWorkspace } from "../auditor/AuditorPage";

interface DashboardData {
  date: string;
  todays_orders_count: number;
  todays_orders: {
    id: number;
    order_no: string;
    customer_name: string;
    status: string;
    total_value: string;
  }[];
  low_stock_alerts: {
    item_id: number;
    sku_code: string;
    item_name: string;
    uom: string;
    qty_available: string;
    reorder_level: string;
  }[];
  variance_alerts: {
    run_no: string;
    run_date: string;
    sku_name: string;
    category: string;
    item_name: string;
    variance_pct: string;
  }[];
  cost_per_packet_by_sku: {
    sku_name: string;
    latest_run_no: string;
    wa_cost_per_packet: string;
    fifo_cost_per_packet: string;
    selling_price: string;
    margin_per_packet: string;
    margin_pct: string;
  }[];
  total_outstanding: string;
  shortages: {
    order_no: string;
    customer_name: string;
    sku_name: string;
    ordered_qty: string;
    available_qty: string;
    shortage_qty: string;
    suggested_batches: number;
    suggestion_text: string;
  }[];
  reconciliation: { ok: boolean; checked_items: number };
}

type OwnerTab = "dashboard" | "reports";

export function OwnerPage() {
  const [tab, setTab] = useState<OwnerTab>("dashboard");
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    apiFetch<DashboardData>("/dashboard/owner")
      .then(setData)
      .catch((err) => setError(formatError(err, "Failed to load dashboard")))
      .finally(() => setLoading(false));
  }, []);

  return (
    <>
      <AppHeader subtitle="Owner Executive View" />
      <main className="container">
        <div className="tabs">
          <button
            className={tab === "dashboard" ? "" : "secondary"}
            onClick={() => setTab("dashboard")}
          >
            Dashboard &amp; Alerts
          </button>
          <button
            className={tab === "reports" ? "" : "secondary"}
            onClick={() => setTab("reports")}
          >
            All Reports &amp; Exports
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {loading && tab === "dashboard" && (
          <div className="card loading-state">Loading executive metrics...</div>
        )}

        {tab === "dashboard" && !loading && data && (
          <div className="stack">
            <div className="kpi-grid">
              <div className="kpi-card">
                <span className="kpi-label">Today&apos;s Orders</span>
                <span className="kpi-value">{data.todays_orders_count}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Total Outstanding</span>
                <span className="kpi-value">{formatINR(data.total_outstanding)}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Low-Stock Alerts</span>
                <span
                  className="kpi-value"
                  style={{ color: data.low_stock_alerts.length > 0 ? "var(--danger-fg)" : "var(--ok-fg)" }}
                >
                  {data.low_stock_alerts.length}
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Variance Alerts</span>
                <span
                  className="kpi-value"
                  style={{ color: data.variance_alerts.length > 0 ? "var(--danger-fg)" : "var(--ok-fg)" }}
                >
                  {data.variance_alerts.length}
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Shortage Orders</span>
                <span
                  className="kpi-value"
                  style={{ color: data.shortages.length > 0 ? "var(--danger-fg)" : "var(--ok-fg)" }}
                >
                  {data.shortages.length}
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Ledger Reconcile</span>
                <span
                  className="kpi-value"
                  style={{ color: data.reconciliation.ok ? "var(--ok-fg)" : "var(--danger-fg)" }}
                >
                  {data.reconciliation.ok ? "SYNCED" : "MISMATCH"}
                </span>
              </div>
            </div>

            <div className="card">
              <h2>Cost per Packet &amp; Margin per SKU</h2>
              {data.cost_per_packet_by_sku.length === 0 ? (
                <div className="empty-state">No production runs completed yet.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>SKU</th>
                        <th>Latest Run</th>
                        <th>WA Cost / Pkt</th>
                        <th>FIFO Cost / Pkt</th>
                        <th>Selling Price</th>
                        <th>Margin</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.cost_per_packet_by_sku.map((c) => (
                        <tr key={c.sku_name}>
                          <td>{c.sku_name}</td>
                          <td>{c.latest_run_no}</td>
                          <td className="num">
                            <strong>{formatINR(c.wa_cost_per_packet)}</strong>
                          </td>
                          <td className="num">{formatINR(c.fifo_cost_per_packet)}</td>
                          <td className="num">{formatINR(c.selling_price)}</td>
                          <td className="num" style={{ color: "var(--ok-fg)", fontWeight: 700 }}>
                            {formatINR(c.margin_per_packet)} ({c.margin_pct}%)
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <h2>Order Shortages &amp; Batch Suggestions</h2>
              {data.shortages.length === 0 ? (
                <div className="empty-state">No pending stock shortages.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Order #</th>
                        <th>Customer</th>
                        <th>SKU</th>
                        <th>Ordered</th>
                        <th>Available</th>
                        <th>Production Suggestion</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.shortages.map((s, idx) => (
                        <tr key={idx}>
                          <td>{s.order_no}</td>
                          <td>{s.customer_name}</td>
                          <td>{s.sku_name}</td>
                          <td className="num">{formatQty(s.ordered_qty, "pkt")}</td>
                          <td className="num">{formatQty(s.available_qty, "pkt")}</td>
                          <td>
                            <span className="badge badge-danger">
                              Short {formatQty(s.shortage_qty, "pkt")} → {s.suggested_batches} batch
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <h2>Low-Stock &amp; Production Variance Alerts</h2>
              {data.low_stock_alerts.length === 0 && data.variance_alerts.length === 0 ? (
                <div className="empty-state">All items above reorder level and within ±3% tolerance.</div>
              ) : (
                <div className="stack">
                  {data.low_stock_alerts.length > 0 && (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Low-Stock Item</th>
                            <th>Available</th>
                            <th>Reorder Level</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.low_stock_alerts.map((l) => (
                            <tr key={l.item_id}>
                              <td>{l.item_name}</td>
                              <td>
                                <span className="badge badge-danger num">
                                  {formatQty(l.qty_available, l.uom)}
                                </span>
                              </td>
                              <td className="num">{formatQty(l.reorder_level, l.uom)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {data.variance_alerts.length > 0 && (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Run #</th>
                            <th>Date</th>
                            <th>Category</th>
                            <th>Item</th>
                            <th>Variance</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.variance_alerts.map((v, idx) => (
                            <tr key={idx}>
                              <td>{v.run_no}</td>
                              <td>{v.run_date}</td>
                              <td>{v.category}</td>
                              <td>{v.item_name}</td>
                              <td>
                                <span className="badge badge-danger num">
                                  {v.variance_pct}% · FLAGGED
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "reports" && <ReportsWorkspace />}
      </main>
    </>
  );
}
