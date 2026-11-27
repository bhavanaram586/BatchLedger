import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { MastersContent } from "./MastersPage";

interface LineCoverage {
  on_hand: string;
  reserved: string;
  available: string;
  shortage: string;
  suggested_batches: number;
  suggestion_text: string;
}

interface OrderLine {
  id: number;
  sku_id: number;
  ordered_qty: string;
  approved_qty: string;
  backorder_qty: string;
  unit_price: string;
  sku: {
    id: number;
    finished_item: { name: string };
  };
  coverage: LineCoverage | null;
}

interface SalesOrder {
  id: number;
  order_no: string;
  order_date: string;
  status: string;
  credit_warning: string;
  customer: { id: number; name: string; state_name: string };
  lines: OrderLine[];
}

type AdminSection = "inbox" | "masters";

export function AdminPage() {
  const { user, logout } = useAuth();
  const [section, setSection] = useState<AdminSection>("inbox");
  const [orders, setOrders] = useState<SalesOrder[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function loadOrders() {
    try {
      const data = await apiFetch<SalesOrder[]>("/sales/orders");
      setOrders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders");
    }
  }

  useEffect(() => {
    void loadOrders();
  }, []);

  async function decide(orderId: number, action: "APPROVE" | "PARTIAL" | "HOLD" | "REJECT") {
    setError(null);
    setMessage(null);
    try {
      const updated = await apiFetch<SalesOrder>(`/sales/orders/${orderId}/decision`, {
        method: "POST",
        body: JSON.stringify({ action, lines: [] }),
      });
      setMessage(`Order ${updated.order_no} updated to ${updated.status}.`);
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed");
    }
  }

  return (
    <>
      <header className="topbar">
        <h1>BatchLedger — Admin Desk</h1>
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
            className={section === "inbox" ? "" : "secondary"}
            onClick={() => setSection("inbox")}
          >
            Orders Inbox ({orders.length})
          </button>
          <button
            className={section === "masters" ? "" : "secondary"}
            onClick={() => setSection("masters")}
          >
            Masters &amp; Recipes
          </button>
        </div>

        {section === "inbox" && (
          <div style={{ display: "grid", gap: "1rem" }}>
            {error && <div className="card error">{error}</div>}
            {message && (
              <div className="card" style={{ color: "#15803d", fontWeight: 700 }}>
                {message}
              </div>
            )}

            <div className="card">
              <h2 style={{ marginTop: 0 }}>Sales Orders Inbox (Stock Coverage &amp; Approval)</h2>
              <table>
                <thead>
                  <tr>
                    <th>Order #</th>
                    <th>Customer</th>
                    <th>Items &amp; Price</th>
                    <th>Stock Coverage</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((o) => {
                    const hasShortage = o.lines.some(
                      (l) => l.coverage && Number(l.coverage.shortage) > 0
                    );
                    const canDecide = ["SUBMITTED", "HOLD", "PARTIAL"].includes(o.status);
                    return (
                      <tr key={o.id}>
                        <td>
                          <strong>{o.order_no}</strong>
                          <div style={{ fontSize: "0.8rem", color: "#78716c" }}>{o.order_date}</div>
                        </td>
                        <td>
                          {o.customer.name}
                          {o.credit_warning && (
                            <div style={{ color: "#b45309", fontSize: "0.8rem" }}>
                              {o.credit_warning}
                            </div>
                          )}
                        </td>
                        <td>
                          {o.lines.map((l) => (
                            <div key={l.id}>
                              {l.sku.finished_item.name}: {l.ordered_qty} pkt @ ₹{l.unit_price}
                              {Number(l.approved_qty) > 0 && ` (Appr: ${l.approved_qty})`}
                              {Number(l.backorder_qty) > 0 && ` (Backorder: ${l.backorder_qty})`}
                            </div>
                          ))}
                        </td>
                        <td>
                          {o.lines.map((l) => {
                            const c = l.coverage;
                            if (!c) return null;
                            const short = Number(c.shortage) > 0;
                            return (
                              <div
                                key={l.id}
                                style={{
                                  fontWeight: 700,
                                  color: short ? "#b91c1c" : "#15803d",
                                }}
                              >
                                Avail: {c.available} / OnHand: {c.on_hand} (Res: {c.reserved})
                                {short && ` — ${c.suggestion_text}`}
                              </div>
                            );
                          })}
                        </td>
                        <td>
                          <span className="badge">{o.status}</span>
                        </td>
                        <td>
                          {canDecide ? (
                            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                              {!hasShortage && (
                                <button onClick={() => void decide(o.id, "APPROVE")}>
                                  Approve
                                </button>
                              )}
                              {hasShortage && (
                                <button onClick={() => void decide(o.id, "PARTIAL")}>
                                  Partial
                                </button>
                              )}
                              <button
                                className="secondary"
                                onClick={() => void decide(o.id, "HOLD")}
                              >
                                Hold
                              </button>
                              <button
                                className="secondary"
                                onClick={() => void decide(o.id, "REJECT")}
                              >
                                Reject
                              </button>
                            </div>
                          ) : (
                            "-"
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {section === "masters" && <MastersContent />}
      </main>
    </>
  );
}
