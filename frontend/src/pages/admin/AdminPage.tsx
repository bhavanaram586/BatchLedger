import React, { useEffect, useState } from "react";
import { apiFetch, downloadApiFile } from "../../api/client";
import { AppHeader } from "../../components/AppHeader";
import { formatError, formatINR, formatQty, statusBadgeClass } from "../../utils/format";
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
  dispatched_qty: string;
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

interface Invoice {
  id: number;
  invoice_no: string;
  order_id: number;
  invoice_date: string;
  place_of_supply_name: string;
  place_of_supply_code: string;
  taxable_value: string;
  cgst_total: string;
  sgst_total: string;
  igst_total: string;
  grand_total: string;
  status: string;
  whatsapp_url: string;
  customer: { name: string };
}

interface Dispatch {
  id: number;
  dispatch_no: string;
  order_id: number;
  dispatch_date: string;
  vehicle_notes: string;
  lines: { id: number; batch_id: number; qty: string }[];
}

interface Payment {
  id: number;
  payment_no: string;
  payment_date: string;
  amount: string;
  mode: string;
  reference: string;
  customer: { id: number; name: string };
}

interface CustomerAgeing {
  customer_id: number;
  customer_name: string;
  total_invoiced: string;
  total_credited: string;
  total_paid: string;
  total_outstanding: string;
  bucket_0_30: string;
  bucket_31_60: string;
  bucket_61_90: string;
  bucket_90_plus: string;
}

type AdminSection = "inbox" | "invoices" | "dispatches" | "payments" | "masters";

export function AdminPage() {
  const [section, setSection] = useState<AdminSection>("inbox");
  const [orders, setOrders] = useState<SalesOrder[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [dispatches, setDispatches] = useState<Dispatch[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [ageing, setAgeing] = useState<CustomerAgeing[]>([]);
  const [customers, setCustomers] = useState<{ id: number; name: string }[]>([]);
  const [payCustomerId, setPayCustomerId] = useState<number>(0);
  const [payAmount, setPayAmount] = useState("4000");
  const [payMode, setPayMode] = useState("UPI");
  const [payRef, setPayRef] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function loadAll() {
    setLoading(true);
    try {
      const [o, inv, dsp, pay, ag, custs] = await Promise.all([
        apiFetch<SalesOrder[]>("/sales/orders"),
        apiFetch<Invoice[]>("/billing/invoices"),
        apiFetch<Dispatch[]>("/billing/dispatches"),
        apiFetch<Payment[]>("/payments"),
        apiFetch<CustomerAgeing[]>("/payments/ageing"),
        apiFetch<{ id: number; name: string }[]>("/masters/parties?party_type=CUSTOMER"),
      ]);
      setOrders(o);
      setInvoices(inv);
      setDispatches(dsp);
      setPayments(pay);
      setAgeing(ag);
      setCustomers(custs);
      if (custs.length > 0 && payCustomerId === 0) setPayCustomerId(custs[0].id);
    } catch (err) {
      setError(formatError(err, "Failed to load admin data"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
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
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Order decision failed"));
    }
  }

  async function postInvoice(orderId: number) {
    setError(null);
    setMessage(null);
    try {
      const inv = await apiFetch<Invoice>("/billing/invoices", {
        method: "POST",
        body: JSON.stringify({ order_id: orderId, invoice_date: new Date().toISOString().slice(0, 10) }),
      });
      setMessage(`Posted GST Invoice ${inv.invoice_no} (${formatINR(inv.grand_total)}).`);
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Invoice failed"));
    }
  }

  async function doDispatch(orderId: number) {
    setError(null);
    setMessage(null);
    try {
      const dsp = await apiFetch<Dispatch>("/billing/dispatches", {
        method: "POST",
        body: JSON.stringify({
          order_id: orderId,
          dispatch_date: new Date().toISOString().slice(0, 10),
          vehicle_notes: "Factory Dispatch",
        }),
      });
      setMessage(`Dispatched ${dsp.dispatch_no} via FEFO.`);
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Dispatch failed"));
    }
  }

  async function issueCreditNote(invoiceId: number) {
    const reason = window.prompt("Enter reason for full credit note (cannot be blank):");
    if (!reason) return;
    setError(null);
    setMessage(null);
    try {
      await apiFetch("/billing/credit-notes", {
        method: "POST",
        body: JSON.stringify({
          invoice_id: invoiceId,
          credit_date: new Date().toISOString().slice(0, 10),
          reason,
          proportion: "1",
          restock_fg: false,
        }),
      });
      setMessage("Credit note issued.");
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Credit note failed"));
    }
  }

  async function handleRecordPayment(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await apiFetch<Payment>("/payments", {
        method: "POST",
        body: JSON.stringify({
          customer_id: payCustomerId,
          payment_date: new Date().toISOString().slice(0, 10),
          amount: payAmount,
          mode: payMode,
          reference: payRef,
          allocations: [],
        }),
      });
      setMessage(`Recorded ${created.payment_no} (${formatINR(created.amount)}).`);
      setPayRef("");
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Payment failed"));
    }
  }

  const invoiceByOrderId = new Map(invoices.map((inv) => [inv.order_id, inv]));

  return (
    <>
      <AppHeader subtitle="Admin Desk" />
      <main className="container">
        <div className="tabs">
          <button
            className={section === "inbox" ? "" : "secondary"}
            onClick={() => setSection("inbox")}
          >
            Orders Inbox ({orders.length})
          </button>
          <button
            className={section === "invoices" ? "" : "secondary"}
            onClick={() => setSection("invoices")}
          >
            Invoices &amp; Credit Notes ({invoices.length})
          </button>
          <button
            className={section === "dispatches" ? "" : "secondary"}
            onClick={() => setSection("dispatches")}
          >
            Dispatches ({dispatches.length})
          </button>
          <button
            className={section === "payments" ? "" : "secondary"}
            onClick={() => setSection("payments")}
          >
            Payments &amp; Ageing ({payments.length})
          </button>
          <button
            className={section === "masters" ? "" : "secondary"}
            onClick={() => setSection("masters")}
          >
            Masters &amp; Recipes
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}
        {loading && orders.length === 0 && (
          <div className="card loading-state">Loading orders and billing ledger...</div>
        )}

        {section === "inbox" && !loading && (
          <div className="card">
            <h2>Sales Orders Inbox (Stock Coverage, Invoice &amp; Dispatch)</h2>
            {orders.length === 0 ? (
              <div className="empty-state">No sales orders submitted yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>Customer</th>
                      <th>Items &amp; Value</th>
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
                      const canInvoice = ["APPROVED", "PARTIAL"].includes(o.status);
                      const canDispatch = ["APPROVED", "PARTIAL", "INVOICED"].includes(o.status);
                      const isDecided = ["APPROVED", "INVOICED", "DISPATCHED"].includes(o.status);
                      const orderTotal = o.lines.reduce(
                        (acc, l) => acc + Number(l.ordered_qty) * Number(l.unit_price),
                        0
                      );
                      const linkedInv = invoiceByOrderId.get(o.id);

                      return (
                        <tr key={o.id}>
                          <td className="num">
                            <strong>{o.order_no}</strong>
                            <div className="muted">{o.order_date}</div>
                          </td>
                          <td>
                            <strong>{o.customer.name}</strong>
                            <div className="muted">{o.customer.state_name}</div>
                            {o.credit_warning && (
                              <div className="badge badge-warn" style={{ marginTop: "0.25rem", whiteSpace: "normal" }}>
                                {o.credit_warning}
                              </div>
                            )}
                          </td>
                          <td>
                            {o.lines.map((l) => (
                              <div key={l.id}>
                                {l.sku.finished_item.name}:{" "}
                                <strong className="num">{formatQty(l.ordered_qty, "pkt")}</strong> @{" "}
                                <span className="num">{formatINR(l.unit_price)}</span>
                                {Number(l.approved_qty) > 0 && (
                                  <span className="muted"> (Appr: {formatQty(l.approved_qty, "pkt")})</span>
                                )}
                                {Number(l.backorder_qty) > 0 && (
                                  <span className="muted"> (Backorder: {formatQty(l.backorder_qty, "pkt")})</span>
                                )}
                              </div>
                            ))}
                            <div style={{ marginTop: "0.3rem" }} className="num">
                              Order Est: <strong>{formatINR(orderTotal)}</strong>
                            </div>
                            {linkedInv && (
                              <div style={{ marginTop: "0.25rem" }}>
                                <span className="badge badge-ok num">
                                  {linkedInv.invoice_no} · {formatINR(linkedInv.grand_total)}
                                </span>
                              </div>
                            )}
                          </td>
                          <td>
                            {o.status === "REJECTED" ? (
                              <span className="badge badge-neutral">Cancelled</span>
                            ) : isDecided ? (
                              <span className="badge badge-ok">
                                {o.status === "DISPATCHED" ? "Dispatched" : "Reserved & Covered"}
                              </span>
                            ) : (
                              o.lines.map((l) => {
                                const c = l.coverage;
                                if (!c) return null;
                                const short = Number(c.shortage) > 0;
                                return (
                                  <div key={l.id} style={{ display: "grid", gap: "0.25rem" }}>
                                    <span className={short ? "badge badge-danger" : "badge badge-ok"}>
                                      {short
                                        ? `SHORT ${formatQty(c.shortage, "pkt")} · ${formatQty(c.available)} avail / ${formatQty(l.ordered_qty)} ord`
                                        : `COVERED · ${formatQty(c.available)} avail`}
                                    </span>
                                    {short && (
                                      <span className="muted" style={{ color: "var(--danger-fg)", fontWeight: 600 }}>
                                        Suggest: {c.suggested_batches} batch ({l.sku.finished_item.name})
                                      </span>
                                    )}
                                  </div>
                                );
                              })
                            )}
                          </td>
                          <td>
                            <span className={statusBadgeClass(o.status)}>{o.status}</span>
                          </td>
                          <td>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                              {canDecide && !hasShortage && (
                                <button className="btn-sm" onClick={() => void decide(o.id, "APPROVE")}>
                                  Approve
                                </button>
                              )}
                              {canDecide && hasShortage && (
                                <button className="btn-sm" onClick={() => void decide(o.id, "PARTIAL")}>
                                  Partial
                                </button>
                              )}
                              {canDecide && (
                                <>
                                  <button
                                    className="secondary btn-sm"
                                    onClick={() => void decide(o.id, "HOLD")}
                                  >
                                    Hold
                                  </button>
                                  <button
                                    className="secondary btn-sm"
                                    onClick={() => void decide(o.id, "REJECT")}
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                              {canInvoice && !linkedInv && (
                                <button className="btn-sm" onClick={() => void postInvoice(o.id)}>
                                  Post Invoice
                                </button>
                              )}
                              {canDispatch && (
                                <button className="btn-sm" onClick={() => void doDispatch(o.id)}>
                                  Dispatch FEFO
                                </button>
                              )}
                              {!canDecide && !canInvoice && !canDispatch && (
                                <span className="muted">Done</span>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {section === "invoices" && (
          <div className="card">
            <h2>Posted GST Invoices</h2>
            {invoices.length === 0 ? (
              <div className="empty-state">No invoices posted yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Invoice #</th>
                      <th>Customer</th>
                      <th>Place of Supply</th>
                      <th>Taxable</th>
                      <th>CGST / SGST / IGST</th>
                      <th>Total</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td className="num">
                          <strong>{inv.invoice_no}</strong>
                          <div className="muted">{inv.invoice_date}</div>
                        </td>
                        <td>{inv.customer.name}</td>
                        <td>
                          {inv.place_of_supply_name} ({inv.place_of_supply_code})
                        </td>
                        <td className="num">{formatINR(inv.taxable_value)}</td>
                        <td className="num">
                          {formatINR(inv.cgst_total)} / {formatINR(inv.sgst_total)} /{" "}
                          {formatINR(inv.igst_total)}
                        </td>
                        <td className="num">
                          <strong>{formatINR(inv.grand_total)}</strong>
                        </td>
                        <td>
                          <span className={statusBadgeClass(inv.status)}>{inv.status}</span>
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                            <button
                              type="button"
                              className="secondary btn-sm"
                              onClick={() => {
                                setError(null);
                                void downloadApiFile(
                                  `/billing/invoices/${inv.id}/pdf`,
                                  `${inv.invoice_no.replace(/\//g, "-")}.pdf`
                                ).catch((err) => setError(formatError(err, "Failed to download PDF")));
                              }}
                            >
                              PDF
                            </button>
                            <a href={inv.whatsapp_url} target="_blank" rel="noreferrer">
                              <button type="button" className="secondary btn-sm">
                                WhatsApp
                              </button>
                            </a>
                            <button
                              type="button"
                              className="secondary btn-sm"
                              onClick={() => {
                                setError(null);
                                void downloadApiFile(
                                  `/billing/invoices/${inv.id}/einvoice-json`,
                                  `einvoice-${inv.invoice_no.replace(/\//g, "-")}.json`
                                ).catch((err) =>
                                  setError(formatError(err, "Failed to download E-Invoice JSON"))
                                );
                              }}
                            >
                              E-Invoice
                            </button>
                            {inv.status === "POSTED" && (
                              <button
                                type="button"
                                className="btn-sm"
                                onClick={() => void issueCreditNote(inv.id)}
                              >
                                Credit Note
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {section === "dispatches" && (
          <div className="card">
            <h2>FEFO Dispatches</h2>
            {dispatches.length === 0 ? (
              <div className="empty-state">No dispatches recorded yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Dispatch #</th>
                      <th>Date</th>
                      <th>Order ID</th>
                      <th>Batch Allocations</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dispatches.map((d) => (
                      <tr key={d.id}>
                        <td>{d.dispatch_no}</td>
                        <td>{d.dispatch_date}</td>
                        <td className="num">#{d.order_id}</td>
                        <td>
                          {d.lines
                            .map((l) => `Batch #${l.batch_id}: ${formatQty(l.qty, "pkt")}`)
                            .join(", ")}
                        </td>
                        <td>{d.vehicle_notes || "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {section === "payments" && (
          <div className="stack">
            <form className="card" onSubmit={handleRecordPayment}>
              <h2>Record Customer Payment (Auto-FIFO Allocation)</h2>
              <div className="grid-row">
                <label>
                  Customer
                  <select
                    value={payCustomerId}
                    onChange={(e) => setPayCustomerId(Number(e.target.value))}
                  >
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Amount (₹)
                  <input value={payAmount} onChange={(e) => setPayAmount(e.target.value)} required />
                </label>
                <label>
                  Mode
                  <select value={payMode} onChange={(e) => setPayMode(e.target.value)}>
                    <option value="UPI">UPI</option>
                    <option value="CASH">CASH</option>
                    <option value="NEFT">NEFT</option>
                    <option value="CHEQUE">CHEQUE</option>
                  </select>
                </label>
                <label>
                  Reference
                  <input value={payRef} onChange={(e) => setPayRef(e.target.value)} />
                </label>
              </div>
              <button type="submit">Record Payment</button>
            </form>

            <div className="card">
              <h2>Customer Outstanding &amp; Ageing</h2>
              {ageing.length === 0 ? (
                <div className="empty-state">No invoices or receivables yet.</div>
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
                      {ageing.map((a) => (
                        <tr key={a.customer_id}>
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
          </div>
        )}

        {section === "masters" && <MastersContent />}
      </main>
    </>
  );
}
