import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

interface StockBalance {
  item_id: number;
  sku_code: string;
  item_name: string;
  item_type: string;
  base_uom_code: string;
  qty_on_hand: string;
  qty_reserved: string;
  qty_available: string;
  avg_unit_cost: string;
  total_value: string;
  reorder_level: string;
  is_low_stock: boolean;
}

interface StockMovement {
  id: number;
  movement_type: string;
  qty: string;
  unit_cost: string;
  value: string;
  running_balance: string;
  source_doc_type: string;
  source_doc_id: number;
  notes: string;
  created_at: string;
}

interface Uom {
  id: number;
  code: string;
}

interface Item {
  id: number;
  sku_code: string;
  name: string;
  item_type: string;
  base_uom: Uom;
}

interface Party {
  id: number;
  name: string;
  party_type: string;
}

interface Purchase {
  id: number;
  grn_no: string;
  purchase_date: string;
  supplier_invoice_no: string;
  supplier: Party;
  lines: {
    id: number;
    qty: string;
    base_qty: string;
    unit_rate: string;
    line_total: string;
    item: Item;
    uom: Uom;
  }[];
}

type ProdTab = "stock" | "purchases";

export function ProductionPage() {
  const { user, logout } = useAuth();
  const [tab, setTab] = useState<ProdTab>("stock");
  const [balances, setBalances] = useState<StockBalance[]>([]);
  const [selectedItemId, setSelectedItemId] = useState<number | null>(null);
  const [ledger, setLedger] = useState<StockMovement[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [uoms, setUoms] = useState<Uom[]>([]);
  const [suppliers, setSuppliers] = useState<Party[]>([]);
  const [purchases, setPurchases] = useState<Purchase[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  // GRN form state
  const [supplierId, setSupplierId] = useState<number>(0);
  const [purchaseDate, setPurchaseDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [supplierInvNo, setSupplierInvNo] = useState("");
  const [lineItemId, setLineItemId] = useState<number>(0);
  const [lineQty, setLineQty] = useState("60");
  const [lineUomId, setLineUomId] = useState<number>(0);
  const [lineRate, setLineRate] = useState("45");

  async function loadAll() {
    try {
      const [b, i, u, p, grns] = await Promise.all([
        apiFetch<StockBalance[]>("/stock/balances"),
        apiFetch<Item[]>("/masters/items"),
        apiFetch<Uom[]>("/masters/uoms"),
        apiFetch<Party[]>("/masters/parties?party_type=SUPPLIER"),
        apiFetch<Purchase[]>("/purchases"),
      ]);
      setBalances(b);
      setItems(i);
      setUoms(u);
      setSuppliers(p);
      setPurchases(grns);
      if (p.length > 0 && supplierId === 0) setSupplierId(p[0].id);
      if (i.length > 0 && lineItemId === 0) {
        setLineItemId(i[0].id);
        setLineUomId(i[0].base_uom.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load production data");
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function openLedger(itemId: number) {
    setSelectedItemId(itemId);
    try {
      const rows = await apiFetch<StockMovement[]>(`/stock/movements?item_id=${itemId}`);
      setLedger(rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load item ledger");
    }
  }

  async function handleCreatePurchase(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await apiFetch<Purchase>("/purchases", {
        method: "POST",
        body: JSON.stringify({
          supplier_id: supplierId,
          purchase_date: purchaseDate,
          supplier_invoice_no: supplierInvNo,
          notes: "Recorded from Production Floor",
          lines: [
            {
              item_id: lineItemId,
              qty: lineQty,
              uom_id: lineUomId,
              unit_rate: lineRate,
            },
          ],
        }),
      });
      setMessage(`Recorded ${created.grn_no} and updated weighted-average stock.`);
      setSupplierInvNo("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record purchase");
    }
  }

  return (
    <>
      <header className="topbar">
        <h1>BatchLedger — Production Floor</h1>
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
          <button className={tab === "stock" ? "" : "secondary"} onClick={() => setTab("stock")}>
            Stock Balances &amp; Ledger
          </button>
          <button
            className={tab === "purchases" ? "" : "secondary"}
            onClick={() => setTab("purchases")}
          >
            Purchases / GRN ({purchases.length})
          </button>
        </div>

        {error && (
          <div className="card error" style={{ marginBottom: "1rem" }}>
            {error}
          </div>
        )}
        {message && (
          <div className="card" style={{ marginBottom: "1rem", color: "#15803d", fontWeight: 600 }}>
            {message}
          </div>
        )}

        {tab === "stock" && (
          <div style={{ display: "grid", gap: "1rem" }}>
            <div className="card">
              <h2 style={{ marginTop: 0 }}>Live Stock Summary (Ledger-Backed)</h2>
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Type</th>
                    <th>On Hand</th>
                    <th>Reserved</th>
                    <th>Available</th>
                    <th>Avg Rate</th>
                    <th>Value</th>
                    <th>Ledger</th>
                  </tr>
                </thead>
                <tbody>
                  {balances.map((b) => (
                    <tr key={b.item_id}>
                      <td>
                        {b.item_name} <small style={{ color: "#78716c" }}>({b.sku_code})</small>
                      </td>
                      <td>
                        <span className="badge">{b.item_type}</span>
                      </td>
                      <td>
                        {b.qty_on_hand} {b.base_uom_code}
                      </td>
                      <td>{b.qty_reserved}</td>
                      <td style={{ fontWeight: 700, color: b.is_low_stock ? "#b91c1c" : "#15803d" }}>
                        {b.qty_available} {b.base_uom_code}
                      </td>
                      <td>₹{b.avg_unit_cost}</td>
                      <td>₹{b.total_value}</td>
                      <td>
                        <button className="secondary" onClick={() => void openLedger(b.item_id)}>
                          View
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {selectedItemId !== null && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>
                  Item Ledger —{" "}
                  {balances.find((b) => b.item_id === selectedItemId)?.item_name || selectedItemId}
                </h3>
                <table>
                  <thead>
                    <tr>
                      <th>Type</th>
                      <th>Qty Delta</th>
                      <th>Unit Cost</th>
                      <th>Value</th>
                      <th>Running Bal</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledger.map((m) => (
                      <tr key={m.id}>
                        <td>{m.movement_type}</td>
                        <td>{m.qty}</td>
                        <td>₹{m.unit_cost}</td>
                        <td>₹{m.value}</td>
                        <td>
                          <strong>{m.running_balance}</strong>
                        </td>
                        <td>{m.notes}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {tab === "purchases" && (
          <div style={{ display: "grid", gap: "1rem" }}>
            <form className="card" onSubmit={handleCreatePurchase}>
              <h2 style={{ marginTop: 0 }}>Record Purchase / GRN</h2>
              <div className="grid-row">
                <label>
                  Supplier
                  <select value={supplierId} onChange={(e) => setSupplierId(Number(e.target.value))}>
                    {suppliers.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Date
                  <input
                    type="date"
                    value={purchaseDate}
                    onChange={(e) => setPurchaseDate(e.target.value)}
                    required
                  />
                </label>
                <label>
                  Supplier Invoice #
                  <input
                    value={supplierInvNo}
                    onChange={(e) => setSupplierInvNo(e.target.value)}
                    placeholder="Optional"
                  />
                </label>
              </div>
              <div className="grid-row">
                <label>
                  Item
                  <select
                    value={lineItemId}
                    onChange={(e) => {
                      const id = Number(e.target.value);
                      setLineItemId(id);
                      const found = items.find((it) => it.id === id);
                      if (found) setLineUomId(found.base_uom.id);
                    }}
                  >
                    {items
                      .filter((i) => i.item_type !== "FINISHED")
                      .map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.name} ({i.base_uom.code})
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Qty
                  <input value={lineQty} onChange={(e) => setLineQty(e.target.value)} required />
                </label>
                <label>
                  UoM
                  <select value={lineUomId} onChange={(e) => setLineUomId(Number(e.target.value))}>
                    {uoms.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.code}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Rate (₹ per UoM)
                  <input value={lineRate} onChange={(e) => setLineRate(e.target.value)} required />
                </label>
              </div>
              <button type="submit">Post GRN</button>
            </form>

            <div className="card">
              <h2 style={{ marginTop: 0 }}>Recent Purchases</h2>
              <table>
                <thead>
                  <tr>
                    <th>GRN #</th>
                    <th>Date</th>
                    <th>Supplier</th>
                    <th>Items</th>
                  </tr>
                </thead>
                <tbody>
                  {purchases.map((p) => (
                    <tr key={p.id}>
                      <td>{p.grn_no}</td>
                      <td>{p.purchase_date}</td>
                      <td>{p.supplier.name}</td>
                      <td>
                        {p.lines
                          .map(
                            (l) =>
                              `${l.item.name}: ${l.qty} ${l.uom.code} (base ${l.base_qty} ${l.item.base_uom.code}) = ₹${l.line_total}`
                          )
                          .join(" | ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </>
  );
}
