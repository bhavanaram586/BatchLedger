import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import {
  createClientUuid,
  defaultOutbox,
  NetworkUnavailableError,
  QueuedOrderPayload,
} from "../../offline/outbox";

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
  const { user, logout } = useAuth();
  const [tab, setTab] = useState<SalesmanTab>("new");
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [queuedOrders, setQueuedOrders] = useState<QueuedOrderPayload[]>([]);
  const [customers, setCustomers] = useState<Party[]>([]);
  const [skus, setSkus] = useState<Sku[]>([]);
  const [orders, setOrders] = useState<SalesOrder[]>([]);
  const [summary, setSummary] = useState<CustomerSummary[]>([]);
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
      // Distinguish network offline/unreachable from server HTTP 4xx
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
      // Fall back to cached customers/SKUs when offline
      const cached = localStorage.getItem(cacheKey);
      if (cached) {
        const parsed = JSON.parse(cached) as { customers: Party[]; skus: Sku[] };
        setCustomers(parsed.customers || []);
        setSkus(parsed.skus || []);
        if ((parsed.customers || []).length === 1 && selectedCustomerId === null) {
          setSelectedCustomerId(parsed.customers[0].id);
        }
      } else {
        setError(err instanceof Error ? err.message : "Failed to load salesman data");
      }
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
  const grandEst = cartLines.reduce((acc, l) => acc + l.lineTotal, 0);

  async function handleSubmitOrder(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCustomerId || cartLines.length === 0) return;
    setError(null);
    setMessage(null);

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

    if (!isOnline) {
      const updated = await defaultOutbox.enqueue(payload);
      setQueuedOrders(updated);
      setCart({});
      setNotes("");
      setMessage(`Offline: order saved locally — queued (${updated.length}).`);
      setTab("orders");
      return;
    }

    try {
      await postOrderToApi(payload);
      setMessage(`Order submitted for ${customerName}.`);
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
        setError(err instanceof Error ? err.message : "Order submission failed");
      }
    }
  }

  const filteredCustomers = customers.filter((c) =>
    c.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <>
      <header className="topbar">
        <h1>BatchLedger — Field Sales</h1>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          {queuedOrders.length > 0 && (
            <span className="badge" style={{ background: "#fee2e2", color: "#991b1b" }}>
              queued ({queuedOrders.length})
            </span>
          )}
          <span className="badge">{user?.username}</span>
          <button className="secondary" onClick={() => void logout()}>
            Logout
          </button>
        </div>
      </header>
      <main className="container" style={{ maxWidth: "620px" }}>
        {!isOnline && (
          <div
            className="card"
            style={{
              marginBottom: "0.75rem",
              background: "#fef3c7",
              borderColor: "#f59e0b",
              fontWeight: 700,
            }}
          >
            Offline Mode — Orders are saved to your device and auto-sync when signal returns.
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
            }}
          >
            <span>
              <strong>queued ({queuedOrders.length})</strong> pending sync
            </span>
            <button onClick={() => void syncQueue()}>Sync Now</button>
          </div>
        )}

        <div className="tabs">
          <button className={tab === "new" ? "" : "secondary"} onClick={() => setTab("new")}>
            Quick Order
          </button>
          <button className={tab === "orders" ? "" : "secondary"} onClick={() => setTab("orders")}>
            My Orders ({orders.length + queuedOrders.length})
          </button>
          <button className={tab === "summary" ? "" : "secondary"} onClick={() => setTab("summary")}>
            Customer Sales
          </button>
        </div>

        {error && (
          <div className="card error" style={{ marginBottom: "0.75rem" }}>
            {error}
          </div>
        )}
        {message && (
          <div className="card" style={{ marginBottom: "0.75rem", color: "#15803d", fontWeight: 700 }}>
            {message}
          </div>
        )}

        {tab === "new" && (
          <form onSubmit={handleSubmitOrder} style={{ display: "grid", gap: "0.9rem" }}>
            <div className="card">
              <label>
                1. Customer Search
                <input
                  placeholder="Search retailer / distributor..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.6rem" }}>
                {filteredCustomers.map((c) => (
                  <button
                    type="button"
                    key={c.id}
                    className={selectedCustomerId === c.id ? "" : "secondary"}
                    onClick={() => setSelectedCustomerId(c.id)}
                  >
                    {c.name}
                  </button>
                ))}
              </div>
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0 }}>2. Tap Products (Packets)</h3>
              <div style={{ display: "grid", gap: "0.75rem" }}>
                {skus.map((s) => {
                  const qty = cart[s.id] || 0;
                  return (
                    <div
                      key={s.id}
                      style={{
                        border: "1px solid #e7e5e4",
                        borderRadius: "8px",
                        padding: "0.75rem",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "0.5rem",
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 700 }}>{s.finished_item.name}</div>
                        <small style={{ color: "#57534e" }}>
                          ₹{s.selling_price}/pkt · {s.pack_size_g} g
                        </small>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                        <button type="button" className="secondary" onClick={() => bumpQty(s.id, -10)}>
                          −10
                        </button>
                        <button type="button" className="secondary" onClick={() => bumpQty(s.id, -1)}>
                          −
                        </button>
                        <input
                          type="number"
                          min={0}
                          style={{ width: "68px", textAlign: "center" }}
                          value={qty}
                          onChange={(e) =>
                            setCart((prev) => ({
                              ...prev,
                              [s.id]: Math.max(0, Number(e.target.value) || 0),
                            }))
                          }
                        />
                        <button type="button" onClick={() => bumpQty(s.id, 1)}>
                          +
                        </button>
                        <button type="button" onClick={() => bumpQty(s.id, 10)}>
                          +10
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0 }}>3. Review &amp; Submit</h3>
              <p style={{ margin: "0.25rem 0", fontWeight: 700 }}>
                Items: {cartLines.length} · Est. Value: ₹{grandEst.toFixed(2)}
              </p>
              <label style={{ marginBottom: "0.75rem" }}>
                Notes (optional)
                <input value={notes} onChange={(e) => setNotes(e.target.value)} />
              </label>
              <button
                type="submit"
                style={{ width: "100%", padding: "0.85rem" }}
                disabled={!selectedCustomerId || cartLines.length === 0}
              >
                {isOnline ? "Submit Order" : "Queue Order Offline"}
              </button>
            </div>
          </form>
        )}

        {tab === "orders" && (
          <div style={{ display: "grid", gap: "0.75rem" }}>
            {queuedOrders.map((q) => (
              <div key={q.client_uuid} className="card" style={{ borderColor: "#f59e0b" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>OFFLINE DRAFT — {q.customer_name}</strong>
                  <span className="badge">QUEUED</span>
                </div>
                <small style={{ color: "#57534e" }}>{q.order_date}</small>
                {q.last_error && <div className="error">{q.last_error}</div>}
              </div>
            ))}
            {orders.map((o) => (
              <div key={o.id} className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>
                    {o.order_no} — {o.customer.name}
                  </strong>
                  <span className="badge">{o.status}</span>
                </div>
                <small style={{ color: "#57534e" }}>{o.order_date}</small>
                <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem" }}>
                  {o.lines.map((l) => (
                    <li key={l.id}>
                      {l.sku.finished_item.name}: {l.ordered_qty} pkt @ ₹{l.unit_price}
                      {Number(l.backorder_qty) > 0 && ` (Backorder: ${l.backorder_qty})`}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}

        {tab === "summary" && (
          <div className="card">
            <h2 style={{ marginTop: 0 }}>My Customer-Wise Sales</h2>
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
                    <td>{s.order_count}</td>
                    <td>{s.total_ordered_qty}</td>
                    <td>₹{s.total_ordered_value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </>
  );
}
