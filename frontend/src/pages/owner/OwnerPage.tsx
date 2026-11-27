import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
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
  const { user, logout } = useAuth();
  const [tab, setTab] = useState<OwnerTab>("dashboard");
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DashboardData>("/dashboard/owner")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard"));
  }, []);

  return (
    <>
      <header className="topbar">
        <h1>BatchLedger — Owner Executive View</h1>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <span className="badge">{user?.role.name}</span>
          <span>{user?.full_name}</span>
          <button className="secondary" onClick={() => void logout()}>
            Logout
          </button>
        </div>
      </header>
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

        {error && <div className="card error">{error}</div>}

        {tab === "dashboard" && data && (
          <div style={{ display: "grid", gap: "1rem" }}>
            <div className="grid-row">
              <div className="card">
                <small style={{ color: "#57534e" }}>Today&apos;s Orders</small>
                <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>{data.todays_orders_count}</div>
              </div>
              <div className="card">
                <small style={{ color: "#57534e" }}>Total Outstanding</small>
                <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>₹{data.total_outstanding}</div>
              </div>
              <div className="card">
                <small style={{ color: "#57534e" }}>Low-Stock Alerts</small>
                <div
                  style={{
                    fontSize: "1.5rem",
                    fontWeight: 700,
                    color: data.low_stock_alerts.length > 0 ? "#b91c1c" : "#15803d",
                  }}
                >
                  {data.low_stock_alerts.length}
                </div>
              </div>
              <div className="card">
                <small style={{ color: "#57534e" }}>Variance Alerts</small>
                <div
                  style={{
                    fontSize: "1.5rem",
                    fontWeight: 700,
                    color: data.variance_alerts.length > 0 ? "#b91c1c" : "#15803d",
                  }}
                >
                  {data.variance_alerts.length}
                </div>
              </div>
              <div className="card">
                <small style={{ color: "#57534e" }}>Shortage Orders</small>
                <div
                  style={{
                    fontSize: "1.5rem",
                    fontWeight: 700,
                    color: data.shortages.length > 0 ? "#b91c1c" : "#15803d",
                  }}
                >
                  {data.shortages.length}
                </div>
              </div>
              <div className="card">
                <small style={{ color: "#57534e" }}>Ledger Reconcile</small>
                <div
                  style={{
                    fontSize: "1.25rem",
                    fontWeight: 700,
                    color: data.reconciliation.ok ? "#15803d" : "#b91c1c",
                  }}
                >
                  {data.reconciliation.ok ? "SYNCED" : "MISMATCH"}
                </div>
              </div>
            </div>

            <div className="card">
              <h2 style={{ marginTop: 0 }}>Cost per Packet &amp; Margin per SKU</h2>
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
                      <td>
                        <strong>₹{c.wa_cost_per_packet}</strong>
                      </td>
                      <td>₹{c.fifo_cost_per_packet}</td>
                      <td>₹{c.selling_price}</td>
                      <td style={{ color: "#15803d", fontWeight: 700 }}>
                        ₹{c.margin_per_packet} ({c.margin_pct}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="card">
              <h2 style={{ marginTop: 0 }}>Order Shortages &amp; Batch Suggestions</h2>
              {data.shortages.length === 0 ? (
                <p style={{ color: "#57534e" }}>No pending stock shortages.</p>
              ) : (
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
                        <td>{s.ordered_qty}</td>
                        <td>{s.available_qty}</td>
                        <td style={{ color: "#b91c1c", fontWeight: 700 }}>{s.suggestion_text}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="card">
              <h2 style={{ marginTop: 0 }}>Low-Stock &amp; Production Variance Alerts</h2>
              {data.low_stock_alerts.length > 0 && (
                <table>
                  <thead>
                    <tr>
                      <th>Item</th>
                      <th>Available</th>
                      <th>Reorder Level</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.low_stock_alerts.map((l) => (
                      <tr key={l.item_id}>
                        <td>{l.item_name}</td>
                        <td style={{ color: "#b91c1c", fontWeight: 700 }}>
                          {l.qty_available} {l.uom}
                        </td>
                        <td>
                          {l.reorder_level} {l.uom}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}

              {data.variance_alerts.length > 0 && (
                <table style={{ marginTop: "0.75rem" }}>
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
                        <td style={{ color: "#b91c1c", fontWeight: 700 }}>{v.variance_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}

        {tab === "reports" && <ReportsWorkspace />}
      </main>
    </>
  );
}
