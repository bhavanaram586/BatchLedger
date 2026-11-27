import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { AppHeader } from "../../components/AppHeader";
import {
  createClientUuid,
  defaultOutbox,
  NetworkUnavailableError,
  QueuedOrderPayload,
} from "../../offline/outbox";
import { formatError, formatINR, formatQty, statusBadgeClass } from "../../utils/format";

interface Party {
  id: number;
  name: string;
  customer_segment: string | null;
  state_name: string;
}

interface Sku {
  id: number;
  pack_size_g: string;
  selling_price: string;
  finished_item: { id: number; name: string; sku_code: string };
}

interface SalesOrder {
  id: number;
  order_no: string;
  order_date: string;
  status: string;
  customer: Party;
  lines: {
    id: number;
    ordered_qty: string;
    approved_qty: string;
    backorder_qty: string;
    unit_price: string;
    sku: Sku;
  }[];
}

interface CustomerSummary {
  customer_id: number;
  customer_name: string;
  order_count: number;
  total_ordered_qty: string;
  total_ordered_value: string;
}

type SalesmanTab = "new" | "orders" | "summary";

export function SalesmanPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<SalesmanTab>("new");
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [queuedOrders, setQueuedOrders] = useState<QueuedOrderPayload[]>([]);
  const [customers, setCustomers] = useState<Party[]>([]);
  const [skus, setSkus] = useState<Sku[]>([]);
  const [orders, setOrders] = useState<SalesOrder[]>([]);
  const [summary, setSummary] = useState<CustomerSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [search, setSearch] = useState("");
  const [selectedCustomerId, setSelectedCustomerId] = useState<number | null>(null);
  const [cart, setCart] = useState<Record<number, number>>({});
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const cacheKey = `batchledger_salesman_cache_${user?.username || "anon"}`;

  async function refreshQueue() {
    const q = await defaultOutbox.list();
    setQueuedOrders(q);
  }

  async function postOrderToApi(payload: QueuedOrderPayload) {
    try {
      await apiFetch<SalesOrder>("/sales/orders", {
        method: "POST",
        body: JSON.stringify({
          client_uuid: payload.client_uuid,
          customer_id: payload.customer_id,
          order_date: payload.order_date,
          notes: payload.notes,
          lines: payload.lines,
        }),
      });
    } catch (err) {
      if (err instanceof TypeError || (typeof navigator !== "undefined" && !navigator.onLine)) {
        throw new NetworkUnavailableError();
      }
      throw err;
    }
  }

  async function syncQueue() {
    const res = await defaultOutbox.sync(postOrderToApi);
    await refreshQueue();
    if (res.synced > 0) {
      setMessage(`Synced ${res.synced} queued order(s) to server.`);
      await loadAll();
    }
  }

  async function loadAll() {
    setLoading(true);
    await refreshQueue();
    try {
      const [c, s, o, sum] = await Promise.all([
        apiFetch<Party[]>("/masters/parties"),
        apiFetch<Sku[]>("/masters/skus"),
        apiFetch<SalesOrder[]>("/sales/orders"),
        apiFetch<CustomerSummary[]>("/sales/my-summary"),
      ]);
      setCustomers(c);
      setSkus(s);
      setOrders(o);
      setSummary(sum);
      localStorage.setItem(cacheKey, JSON.stringify({ customers: c, skus: s }));
      if (c.length === 1 && selectedCustomerId === null) {
        setSelectedCustomerId(c[0].id);
      }
    } catch (err) {
      const cached = localStorage.getItem(cacheKey);
      if (cached) {
        const parsed = JSON.parse(cached) as { customers: Party[]; skus: Sku[] };
        setCustomers(parsed.customers || []);
        setSkus(parsed.skus || []);
        if ((parsed.customers || []).length === 1 && selectedCustomerId === null) {
          setSelectedCustomerId(parsed.customers[0].id);
        }
      } else {
        setError(formatError(err, "Failed to load salesman data"));
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
    const onOnline = () => {
      setIsOnline(true);
      void syncQueue();
    };
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  function bumpQty(skuId: number, delta: number) {
    setCart((prev) => {
      const next = Math.max(0, (prev[skuId] || 0) + delta);
      return { ...prev, [skuId]: next };
    });
  }

  const cartLines = skus
    .filter((s) => (cart[s.id] || 0) > 0)
    .map((s) => ({
      sku: s,
      qty: cart[s.id],
      lineTotal: cart[s.id] * Number(s.selling_price),
    }));
  const totalPackets = cartLines.reduce((acc, l) => acc + l.qty, 0);
  const grandEst = cartLines.reduce((acc, l) => acc + l.lineTotal, 0);

  async function handleSubmitOrder(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCustomerId || cartLines.length === 0) return;
    setError(null);
    setMessage(null);
    setSubmitting(true);

    const customerName =
      customers.find((c) => c.id === selectedCustomerId)?.name || `Customer #${selectedCustomerId}`;
    const payload: QueuedOrderPayload = {
      client_uuid: createClientUuid(),
      customer_id: selectedCustomerId,
      customer_name: customerName,
      order_date: new Date().toISOString().slice(0, 10),
      notes,
      lines: cartLines.map((l) => ({ sku_id: l.sku.id, ordered_qty: String(l.qty) })),
      queued_at: new Date().toISOString(),
    };

    try {
      if (!isOnline) {
        const updated = await defaultOutbox.enqueue(payload);
        setQueuedOrders(updated);
        setCart({});
        setNotes("");
        setMessage(`Offline: order saved locally — queued (${updated.length}).`);
        setTab("orders");
        return;
      }

      await postOrderToApi(payload);
      setMessage(`Order placed for ${customerName} (${totalPackets} pkt · ${formatINR(grandEst)}).`);
      setCart({});
      setNotes("");
      await loadAll();
      setTab("orders");
    } catch (err) {
      if (err instanceof NetworkUnavailableError) {
        const updated = await defaultOutbox.enqueue(payload);
        setQueuedOrders(updated);
        setCart({});
        setNotes("");
        setMessage(`Network dropped: order queued locally — queued (${updated.length}).`);
        setTab("orders");
      } else {
        setError(formatError(err, "Order submission failed"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  const filteredCustomers = customers.filter((c) =>
    c.name.toLowerCase().includes(search.toLowerCase())
  );
  const selectedCustomerName =
    customers.find((c) => c.id === selectedCustomerId)?.name || "Select customer";

  return (
    <>
      <AppHeader
        subtitle="Field Sales"
        extra={
          queuedOrders.length > 0 ? (
            <span className="badge badge-warn">queued ({queuedOrders.length})</span>
          ) : null
        }
      />

      <main className="container-mobile">
        {!isOnline && (
          <div className="alert alert-warn">
            Offline Mode — Orders save to your phone and auto-sync when online.
          </div>
        )}

        {queuedOrders.length > 0 && isOnline && (
          <div
            className="card"
            style={{
              marginBottom: "0.75rem",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "0.5rem",
            }}
          >
            <span>
              <strong>queued ({queuedOrders.length})</strong> waiting to sync
            </span>
            <button type="button" className="tap-btn" onClick={() => void syncQueue()}>
              Sync Now
            </button>
          </div>
        )}

        <div className="tabs">
          <button
            type="button"
            className={`tap-btn ${tab === "new" ? "" : "secondary"}`}
            onClick={() => setTab("new")}
          >
            Quick Order
          </button>
          <button
            type="button"
            className={`tap-btn ${tab === "orders" ? "" : "secondary"}`}
            onClick={() => setTab("orders")}
          >
            My Orders ({orders.length + queuedOrders.length})
          </button>
          <button
            type="button"
            className={`tap-btn ${tab === "summary" ? "" : "secondary"}`}
            onClick={() => setTab("summary")}
          >
            Customer Sales
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}

        {loading && customers.length === 0 ? (
          <div className="card loading-state">Loading your customers and products...</div>
        ) : null}

        {tab === "new" && !loading && (
          <form onSubmit={handleSubmitOrder} className="stack">
            <div className="card">
              <label>
                1. Customer Search
                <input
                  type="search"
                  placeholder="Search retailer or distributor..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </label>
              {filteredCustomers.length === 0 ? (
                <div className="empty-state" style={{ marginTop: "0.65rem" }}>
                  No customers match &ldquo;{search}&rdquo;.
                </div>
              ) : (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.7rem" }}>
                  {filteredCustomers.map((c) => (
                    <button
                      type="button"
                      key={c.id}
                      className={`tap-btn ${selectedCustomerId === c.id ? "" : "secondary"}`}
                      onClick={() => setSelectedCustomerId(c.id)}
                    >
                      {c.name}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="card">
              <h3>2. Tap Products (Packets)</h3>
              {skus.length === 0 ? (
                <div className="empty-state">No active SKUs configured yet.</div>
              ) : (
                <div className="stack" style={{ gap: "0.7rem" }}>
                  {skus.map((s) => {
                    const qty = cart[s.id] || 0;
                    return (
                      <div key={s.id} className="product-tile">
                        <div className="product-tile-head">
                          <div>
                            <div style={{ fontWeight: 700, fontSize: "1rem" }}>
                              {s.finished_item.name}
                            </div>
                            <span className="muted">
                              {formatINR(s.selling_price)}/pkt · {formatQty(s.pack_size_g, "g")}
                            </span>
                          </div>
                          {qty > 0 && (
                            <span className="badge badge-ok num">
                              {formatINR(qty * Number(s.selling_price))}
                            </span>
                          )}
                        </div>
                        <div className="stepper-row">
                          <button
                            type="button"
                            className="secondary"
                            onClick={() => bumpQty(s.id, -10)}
                          >
                            −10
                          </button>
                          <button
                            type="button"
                            className="secondary"
                            onClick={() => bumpQty(s.id, -1)}
                          >
                            −1
                          </button>
                          <input
                            type="number"
                            min={0}
                            aria-label={`${s.finished_item.name} quantity`}
                            value={qty}
                            onChange={(e) =>
                              setCart((prev) => ({
                                ...prev,
                                [s.id]: Math.max(0, Number(e.target.value) || 0),
                              }))
                            }
                          />
                          <button type="button" onClick={() => bumpQty(s.id, 1)}>
                            +1
                          </button>
                          <button type="button" onClick={() => bumpQty(s.id, 10)}>
                            +10
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="card">
              <label>
                Delivery Notes (optional)
                <input
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g. Morning tempo route"
                />
              </label>
            </div>

            <div className="sticky-submit-bar">
              <div className="sticky-summary-line">
                <span>
                  {selectedCustomerName} · <span className="num">{totalPackets} pkt</span>
                </span>
                <span className="num">{formatINR(grandEst)}</span>
              </div>
              <button
                type="submit"
                className="tap-btn"
                style={{ width: "100%" }}
                disabled={submitting || !selectedCustomerId || cartLines.length === 0}
              >
                {submitting
                  ? "Submitting..."
                  : isOnline
                    ? `Submit Order (${totalPackets} pkt · ${formatINR(grandEst)})`
                    : `Queue Order Offline (${totalPackets} pkt)`}
              </button>
            </div>
          </form>
        )}

        {tab === "orders" && (
          <div className="stack">
            {queuedOrders.length === 0 && orders.length === 0 ? (
              <div className="card empty-state">
                No orders yet — switch to Quick Order to place your first order.
              </div>
            ) : null}

            {queuedOrders.map((q) => (
              <div key={q.client_uuid} className="card" style={{ borderColor: "#f59e0b" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                  <strong>OFFLINE DRAFT · {q.customer_name}</strong>
                  <span className="badge badge-warn">QUEUED</span>
                </div>
                <div className="muted">{q.order_date}</div>
                {q.last_error && (
                  <div className="alert alert-error" style={{ marginTop: "0.5rem", marginBottom: 0 }}>
                    {q.last_error}
                  </div>
                )}
              </div>
            ))}

            {orders.map((o) => {
              const orderTotal = o.lines.reduce(
                (acc, l) => acc + Number(l.ordered_qty) * Number(l.unit_price),
                0
              );
              return (
                <div key={o.id} className="card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                    <strong>
                      {o.order_no} · {o.customer.name}
                    </strong>
                    <span className={statusBadgeClass(o.status)}>{o.status}</span>
                  </div>
                  <div className="muted" style={{ marginBottom: "0.45rem" }}>
                    {o.order_date} · Est. Total:{" "}
                    <strong className="num">{formatINR(orderTotal)}</strong>
                  </div>
                  <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
                    {o.lines.map((l) => (
                      <li key={l.id}>
                        {l.sku.finished_item.name}:{" "}
                        <strong className="num">{formatQty(l.ordered_qty, "pkt")}</strong> @{" "}
                        <span className="num">{formatINR(l.unit_price)}</span>
                        {Number(l.backorder_qty) > 0 && (
                          <span className="badge badge-warn" style={{ marginLeft: "0.4rem" }}>
                            Backorder {formatQty(l.backorder_qty, "pkt")}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        )}

        {tab === "summary" && (
          <div className="card">
            <h2>My Customer-Wise Sales</h2>
            {summary.length === 0 ? (
              <div className="empty-state">No sales recorded for your customers yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Customer</th>
                      <th>Orders</th>
                      <th>Total Qty</th>
                      <th>Total Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.map((s) => (
                      <tr key={s.customer_id}>
                        <td>{s.customer_name}</td>
                        <td className="num">{s.order_count}</td>
                        <td className="num">{formatQty(s.total_ordered_qty, "pkt")}</td>
                        <td className="num">
                          <strong>{formatINR(s.total_ordered_value)}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </main>
    </>
  );
}
