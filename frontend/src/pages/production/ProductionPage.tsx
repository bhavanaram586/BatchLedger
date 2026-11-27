import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { AppHeader } from "../../components/AppHeader";
import { formatError, formatINR, formatQty, formatRate, normalizeUnit } from "../../utils/format";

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
  tolerance_pct: string;
  base_uom: Uom;
}

interface RecipeLine {
  id: number;
  item_id: number;
  qty_per_batch: string;
  item: Item;
}

interface Sku {
  id: number;
  pack_size_g: string;
  packets_per_carton: number;
  expected_packets_per_batch: string;
  finished_item: Item;
  pouch_item: Item;
  carton_item: Item;
  recipe: {
    id: number;
    name: string;
    output_qty_kg: string;
    lines: RecipeLine[];
  };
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

interface ProductionRun {
  id: number;
  run_no: string;
  run_date: string;
  batches_count: string;
  expected_packets: string;
  good_packets: string;
  yield_variance_pct: string;
  yield_flagged: boolean;
  total_cost: string;
  cost_per_packet: string;
  sku: Sku;
  issues: {
    id: number;
    issue_category: string;
    planned_qty: string;
    actual_qty: string;
    variance_pct: string;
    is_flagged: boolean;
    item: Item;
  }[];
  output: {
    damaged_pouches: string;
    cartons_used: string;
    scrap_kg: string;
    batch: { batch_no: string; expiry_date: string; qty_remaining: string };
  } | null;
}

interface RunCostSummary {
  run_id: number;
  run_no: string;
  run_date: string;
  sku_name: string;
  good_packets: string;
  output_kg: string;
  material_cost: string;
  packaging_cost: string;
  total_overhead: string;
  wa_run_total: string;
  wa_cost_per_packet: string;
  selling_price: string;
  margin_per_packet: string;
  margin_pct: string;
  fifo_run_total: string;
  fifo_cost_per_packet: string;
  books_method_note: string;
}

interface ProductionPlan {
  sku_plans: {
    sku_id: number;
    sku_name: string;
    pending_order_qty: string;
    available_fg_qty: string;
    net_shortage_qty: string;
    recommended_batches: number;
  }[];
  material_requirements: {
    item_id: number;
    item_name: string;
    uom: string;
    required_qty: string;
    on_hand_qty: string;
    purchase_shortfall_qty: string;
  }[];
}

type ProdTab = "runs" | "plan" | "costing" | "stock" | "purchases";

const TA_LABELS: Record<string, string> = {
  subtitle: "உற்பத்தி தளம்",
  runs: "உற்பத்தி ஓட்டங்கள்",
  plan: "உற்பத்தி திட்டம்",
  costing: "செலவு & மேல்நிலை",
  stock: "சரக்கு இருப்பு",
  purchases: "கொள்முதல் / GRN",
  newRun: "புதிய உற்பத்தி ஓட்டம் (திட்டம் vs உண்மை)",
  goodPkts: "நல்ல பாக்கெட்டுகள்",
  damaged: "சேதமான பைகள்",
  cartons: "பெட்டிகள்",
  postRun: "உற்பத்தி பதிவு செய்",
};

const EN_LABELS: Record<string, string> = {
  subtitle: "Production Floor",
  runs: "Production Runs",
  plan: "Production Plan",
  costing: "Overheads & Costing",
  stock: "Stock Balances & Ledger",
  purchases: "Purchases / GRN",
  newRun: "New Production Run (Planned vs Actual)",
  goodPkts: "Good Packets",
  damaged: "Damaged Pouches",
  cartons: "Cartons Used",
  postRun: "Post Production Run",
};

function calcPct(planned: number, actual: number): number {
  if (planned <= 0) return 0;
  return ((actual - planned) / planned) * 100;
}

export function ProductionPage() {
  const [tab, setTab] = useState<ProdTab>("runs");
  const [lang, setLang] = useState<"en" | "ta">("en");
  const t = lang === "ta" ? TA_LABELS : EN_LABELS;
  const [plan, setPlan] = useState<ProductionPlan | null>(null);
  const [balances, setBalances] = useState<StockBalance[]>([]);
  const [selectedItemId, setSelectedItemId] = useState<number | null>(null);
  const [ledger, setLedger] = useState<StockMovement[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [uoms, setUoms] = useState<Uom[]>([]);
  const [skus, setSkus] = useState<Sku[]>([]);
  const [suppliers, setSuppliers] = useState<Party[]>([]);
  const [purchases, setPurchases] = useState<Purchase[]>([]);
  const [runs, setRuns] = useState<ProductionRun[]>([]);
  const [costing, setCosting] = useState<RunCostSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [ohRunId, setOhRunId] = useState<string>("");
  const [ohMonthKey, setOhMonthKey] = useState<string>(new Date().toISOString().slice(0, 7));
  const [ohCategory, setOhCategory] = useState<string>("LABOUR");
  const [ohAmount, setOhAmount] = useState<string>("1200");
  const [ohNotes, setOhNotes] = useState<string>("");

  const [supplierId, setSupplierId] = useState<number>(0);
  const [purchaseDate, setPurchaseDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [supplierInvNo, setSupplierInvNo] = useState("");
  const [lineItemId, setLineItemId] = useState<number>(0);
  const [lineQty, setLineQty] = useState("60");
  const [lineUomId, setLineUomId] = useState<number>(0);
  const [lineRate, setLineRate] = useState("45");

  const [runSkuId, setRunSkuId] = useState<number>(0);
  const [batchesCount, setBatchesCount] = useState("1");
  const [runDate, setRunDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [rawActuals, setRawActuals] = useState<Record<number, string>>({});
  const [goodPackets, setGoodPackets] = useState("188");
  const [damagedPouches, setDamagedPouches] = useState("6");
  const [cartonsUsed, setCartonsUsed] = useState("9");
  const [scrapKg, setScrapKg] = useState("0");

  function syncDefaultRawInputs(sku: Sku, batchesStr: string) {
    const b = Number(batchesStr) || 1;
    const next: Record<number, string> = {};
    for (const line of sku.recipe.lines) {
      next[line.item_id] = String(Number(line.qty_per_batch) * b);
    }
    setRawActuals(next);
  }

  async function loadAll() {
    setLoading(true);
    try {
      const [b, i, u, s, p, grns, r, c, pl] = await Promise.all([
        apiFetch<StockBalance[]>("/stock/balances"),
        apiFetch<Item[]>("/masters/items"),
        apiFetch<Uom[]>("/masters/uoms"),
        apiFetch<Sku[]>("/masters/skus"),
        apiFetch<Party[]>("/masters/parties?party_type=SUPPLIER"),
        apiFetch<Purchase[]>("/purchases"),
        apiFetch<ProductionRun[]>("/production/runs"),
        apiFetch<RunCostSummary[]>("/costing/runs"),
        apiFetch<ProductionPlan>("/production/plan"),
      ]);
      setBalances(b);
      setItems(i);
      setUoms(u);
      setSkus(s);
      setSuppliers(p);
      setPurchases(grns);
      setRuns(r);
      setCosting(c);
      setPlan(pl);
      if (p.length > 0 && supplierId === 0) setSupplierId(p[0].id);
      if (i.length > 0 && lineItemId === 0) {
        setLineItemId(i[0].id);
        setLineUomId(i[0].base_uom.id);
      }
      if (s.length > 0 && runSkuId === 0) {
        setRunSkuId(s[0].id);
        syncDefaultRawInputs(s[0], batchesCount);
      }
    } catch (err) {
      setError(formatError(err, "Failed to load production data"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  const selectedSku = skus.find((s) => s.id === runSkuId);
  const batchesNum = Number(batchesCount) || 0;
  const expectedPkts = selectedSku
    ? Number(selectedSku.expected_packets_per_batch) * batchesNum
    : 0;
  const yieldVar = calcPct(expectedPkts, Number(goodPackets) || 0);
  const yieldTol = selectedSku ? Number(selectedSku.finished_item.tolerance_pct) : 3;
  const yieldFlagged = Math.abs(yieldVar) > yieldTol;

  async function openLedger(itemId: number) {
    setSelectedItemId(itemId);
    try {
      const rows = await apiFetch<StockMovement[]>(`/stock/movements?item_id=${itemId}`);
      setLedger(rows);
    } catch (err) {
      setError(formatError(err, "Failed to load item ledger"));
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
      setError(formatError(err, "Failed to record purchase"));
    }
  }

  async function handleCreateRun(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSku) return;
    setError(null);
    setMessage(null);
    try {
      const raw_issues = selectedSku.recipe.lines.map((l) => ({
        item_id: l.item_id,
        actual_qty: rawActuals[l.item_id] || "0",
      }));
      const created = await apiFetch<ProductionRun>("/production/runs", {
        method: "POST",
        body: JSON.stringify({
          sku_id: selectedSku.id,
          batches_count: batchesCount,
          run_date: runDate,
          raw_issues,
          good_packets: goodPackets,
          damaged_pouches: damagedPouches,
          cartons_used: cartonsUsed,
          scrap_kg: scrapKg,
        }),
      });
      setMessage(
        `Saved ${created.run_no}: ${formatQty(created.good_packets, "pkt")} into Batch ${created.output?.batch.batch_no}.`
      );
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Failed to save production run"));
    }
  }

  async function handleAddOverhead(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiFetch("/costing/overheads", {
        method: "POST",
        body: JSON.stringify({
          production_run_id: ohRunId ? Number(ohRunId) : null,
          month_key: ohMonthKey,
          category: ohCategory,
          amount: ohAmount,
          notes: ohNotes,
        }),
      });
      setMessage("Overhead recorded and packet costing recalculated.");
      setOhNotes("");
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Failed to record overhead"));
    }
  }

  return (
    <>
      <AppHeader
        subtitle={t.subtitle}
        extra={
          <button
            type="button"
            className="btn-header"
            onClick={() => setLang((prev) => (prev === "en" ? "ta" : "en"))}
          >
            {lang === "en" ? "தமிழ்" : "English"}
          </button>
        }
      />

      <main className="container">
        <div className="tabs">
          <button className={tab === "runs" ? "" : "secondary"} onClick={() => setTab("runs")}>
            {t.runs} ({runs.length})
          </button>
          <button className={tab === "plan" ? "" : "secondary"} onClick={() => setTab("plan")}>
            {t.plan}
          </button>
          <button
            className={tab === "costing" ? "" : "secondary"}
            onClick={() => setTab("costing")}
          >
            {t.costing}
          </button>
          <button className={tab === "stock" ? "" : "secondary"} onClick={() => setTab("stock")}>
            {t.stock}
          </button>
          <button
            className={tab === "purchases" ? "" : "secondary"}
            onClick={() => setTab("purchases")}
          >
            {t.purchases} ({purchases.length})
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}
        {loading && skus.length === 0 && (
          <div className="card loading-state">Loading production floor data...</div>
        )}

        {tab === "runs" && !loading && (
          <div className="stack">
            <form className="card" onSubmit={handleCreateRun}>
              <h2>{t.newRun}</h2>
              <div className="grid-row">
                <label>
                  SKU
                  <select
                    value={runSkuId}
                    onChange={(e) => {
                      const id = Number(e.target.value);
                      setRunSkuId(id);
                      const found = skus.find((s) => s.id === id);
                      if (found) syncDefaultRawInputs(found, batchesCount);
                    }}
                  >
                    {skus.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.finished_item.name} ({formatQty(s.expected_packets_per_batch, "pkt/batch")})
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Batches
                  <input
                    value={batchesCount}
                    onChange={(e) => {
                      setBatchesCount(e.target.value);
                      if (selectedSku) syncDefaultRawInputs(selectedSku, e.target.value);
                    }}
                    required
                  />
                </label>
                <label>
                  Run Date
                  <input
                    type="date"
                    value={runDate}
                    onChange={(e) => setRunDate(e.target.value)}
                    required
                  />
                </label>
              </div>

              {selectedSku && (
                <>
                  <h3>Raw Materials Issued (Planned vs Actual)</h3>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Ingredient</th>
                          <th>Planned</th>
                          <th>Actual Issued</th>
                          <th>Variance</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedSku.recipe.lines.map((l) => {
                          const planned = Number(l.qty_per_batch) * batchesNum;
                          const actual = Number(rawActuals[l.item_id] ?? planned);
                          const pct = calcPct(planned, actual);
                          const flagged = Math.abs(pct) > Number(l.item.tolerance_pct);
                          return (
                            <tr key={l.id}>
                              <td>{l.item.name}</td>
                              <td className="num">
                                <strong>{formatQty(planned, l.item.base_uom.code)}</strong>
                              </td>
                              <td>
                                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                                  <input
                                    style={{ width: "110px" }}
                                    value={rawActuals[l.item_id] ?? ""}
                                    onChange={(e) =>
                                      setRawActuals((prev) => ({
                                        ...prev,
                                        [l.item_id]: e.target.value,
                                      }))
                                    }
                                    required
                                  />
                                  <span className="muted">{normalizeUnit(l.item.base_uom.code)}</span>
                                </div>
                              </td>
                              <td>
                                <span
                                  className={`num ${flagged ? "badge badge-danger" : "badge badge-ok"}`}
                                >
                                  {pct >= 0 ? "+" : ""}
                                  {pct.toFixed(2)}% · {flagged ? "FLAGGED" : "OK"}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  <h3 style={{ marginTop: "1rem" }}>Output &amp; Packaging</h3>
                  <div className="grid-row">
                    <label>
                      {t.goodPkts} (Planned: {formatQty(expectedPkts, "pkt")})
                      <input
                        value={goodPackets}
                        onChange={(e) => setGoodPackets(e.target.value)}
                        required
                      />
                    </label>
                    <label>
                      {t.damaged}
                      <input
                        value={damagedPouches}
                        onChange={(e) => setDamagedPouches(e.target.value)}
                        required
                      />
                    </label>
                    <label>
                      {t.cartons}
                      <input
                        value={cartonsUsed}
                        onChange={(e) => setCartonsUsed(e.target.value)}
                        required
                      />
                    </label>
                    <label>
                      Scrap (kg)
                      <input value={scrapKg} onChange={(e) => setScrapKg(e.target.value)} />
                    </label>
                  </div>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.6rem",
                      marginBottom: "0.85rem",
                      flexWrap: "wrap",
                    }}
                  >
                    <strong>Live Yield Variance:</strong>
                    <span className={`num ${yieldFlagged ? "badge badge-danger" : "badge badge-ok"}`}>
                      {yieldVar >= 0 ? "+" : ""}
                      {yieldVar.toFixed(2)}% · {yieldFlagged ? "FLAGGED" : "OK"} (±{yieldTol}%)
                    </span>
                  </div>
                </>
              )}
              <button type="submit">{t.postRun}</button>
            </form>

            <div className="card">
              <h2>Completed Production Runs &amp; FG Batches</h2>
              {runs.length === 0 ? (
                <div className="empty-state">No production runs recorded yet.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Run #</th>
                        <th>SKU</th>
                        <th>Good / Planned</th>
                        <th>Yield Var</th>
                        <th>Damaged Pouches</th>
                        <th>Batch &amp; Expiry</th>
                        <th>Total Run Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.map((r) => (
                        <tr key={r.id}>
                          <td>{r.run_no}</td>
                          <td>{r.sku.finished_item.name}</td>
                          <td className="num">
                            {formatQty(r.good_packets)} / {formatQty(r.expected_packets, "pkt")}
                          </td>
                          <td>
                            <span
                              className={`num ${r.yield_flagged ? "badge badge-danger" : "badge badge-ok"}`}
                            >
                              {r.yield_variance_pct}% · {r.yield_flagged ? "FLAGGED" : "OK"}
                            </span>
                          </td>
                          <td className="num">{formatQty(r.output?.damaged_pouches ?? "0", "pcs")}</td>
                          <td>
                            {r.output?.batch.batch_no} (Exp: {r.output?.batch.expiry_date})
                          </td>
                          <td className="num">
                            <strong>{formatINR(r.total_cost)}</strong>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "plan" && plan && (
          <div className="stack">
            <div className="card">
              <h2>Production Plan from Pending Orders</h2>
              {plan.sku_plans.length === 0 ? (
                <div className="empty-state">No pending orders require production right now.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>SKU</th>
                        <th>Pending Orders</th>
                        <th>Available FG</th>
                        <th>Net Shortage</th>
                        <th>Recommended Batches</th>
                      </tr>
                    </thead>
                    <tbody>
                      {plan.sku_plans.map((p) => {
                        const short = Number(p.net_shortage_qty) > 0;
                        return (
                          <tr key={p.sku_id}>
                            <td>{p.sku_name}</td>
                            <td className="num">{formatQty(p.pending_order_qty, "pkt")}</td>
                            <td className="num">{formatQty(p.available_fg_qty, "pkt")}</td>
                            <td>
                              <span className={`num ${short ? "badge badge-danger" : "badge badge-ok"}`}>
                                {formatQty(p.net_shortage_qty, "pkt")}
                              </span>
                            </td>
                            <td className="num">
                              <strong>{p.recommended_batches}</strong>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
            <div className="card">
              <h2>Raw &amp; Packing Material Rollup</h2>
              {plan.material_requirements.length === 0 ? (
                <div className="empty-state">No additional batch materials needed.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Item</th>
                        <th>Required</th>
                        <th>On Hand</th>
                        <th>Purchase Shortfall</th>
                      </tr>
                    </thead>
                    <tbody>
                      {plan.material_requirements.map((m) => (
                        <tr key={m.item_id}>
                          <td>{m.item_name}</td>
                          <td className="num">{formatQty(m.required_qty, m.uom)}</td>
                          <td className="num">{formatQty(m.on_hand_qty, m.uom)}</td>
                          <td className="num">
                            {Number(m.purchase_shortfall_qty) > 0 ? (
                              <span className="badge badge-danger">
                                {formatQty(m.purchase_shortfall_qty, m.uom)}
                              </span>
                            ) : (
                              <span className="badge badge-ok">Covered</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "costing" && (
          <div className="stack">
            <form className="card" onSubmit={handleAddOverhead}>
              <h2>Record Overhead (Run Direct or Monthly kg-Allocated)</h2>
              <div className="grid-row">
                <label>
                  Target Run (blank = Monthly Pool)
                  <select value={ohRunId} onChange={(e) => setOhRunId(e.target.value)}>
                    <option value="">Monthly Pool ({ohMonthKey})</option>
                    {runs.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.run_no} — {r.sku.finished_item.name} ({r.run_date})
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Month (YYYY-MM)
                  <input
                    value={ohMonthKey}
                    onChange={(e) => setOhMonthKey(e.target.value)}
                    required
                  />
                </label>
                <label>
                  Category
                  <select value={ohCategory} onChange={(e) => setOhCategory(e.target.value)}>
                    <option value="LABOUR">LABOUR</option>
                    <option value="GAS_POWER">GAS_POWER</option>
                    <option value="OTHER">OTHER</option>
                  </select>
                </label>
                <label>
                  Amount (₹)
                  <input value={ohAmount} onChange={(e) => setOhAmount(e.target.value)} required />
                </label>
                <label>
                  Notes
                  <input value={ohNotes} onChange={(e) => setOhNotes(e.target.value)} />
                </label>
              </div>
              <button type="submit">Post Overhead</button>
            </form>

            <div className="card">
              <h2>Cost per Packet (Weighted Avg Books vs FIFO)</h2>
              {costing.length === 0 ? (
                <div className="empty-state">Complete a production run to see packet costing.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Run #</th>
                        <th>SKU</th>
                        <th>Good Output</th>
                        <th>Mat + Pkg</th>
                        <th>Overhead</th>
                        <th>WA Total / Pkt</th>
                        <th>Margin vs Price</th>
                        <th>FIFO Comparison</th>
                      </tr>
                    </thead>
                    <tbody>
                      {costing.map((c) => (
                        <tr key={c.run_id}>
                          <td>{c.run_no}</td>
                          <td>{c.sku_name}</td>
                          <td className="num">
                            {formatQty(c.good_packets, "pkt")} ({formatQty(c.output_kg, "kg")})
                          </td>
                          <td className="num">
                            {formatINR(c.material_cost)} + {formatINR(c.packaging_cost)}
                          </td>
                          <td className="num">{formatINR(c.total_overhead)}</td>
                          <td className="num">
                            <strong>
                              {formatINR(c.wa_run_total)} ({formatINR(c.wa_cost_per_packet)}/pkt)
                            </strong>
                          </td>
                          <td className="num" style={{ color: "var(--ok-fg)", fontWeight: 700 }}>
                            {formatINR(c.margin_per_packet)} ({c.margin_pct}%)
                          </td>
                          <td className="num">
                            {formatINR(c.fifo_run_total)} ({formatINR(c.fifo_cost_per_packet)}/pkt)
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "stock" && (
          <div className="stack">
            <div className="card">
              <h2>Live Stock Summary (Ledger-Backed)</h2>
              <div className="table-wrap">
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
                          {b.item_name} <span className="muted">({b.sku_code})</span>
                        </td>
                        <td>
                          <span className="badge badge-neutral">{b.item_type}</span>
                        </td>
                        <td className="num">{formatQty(b.qty_on_hand, b.base_uom_code)}</td>
                        <td className="num">{formatQty(b.qty_reserved, b.base_uom_code)}</td>
                        <td>
                          <span
                            className={`num ${b.is_low_stock ? "badge badge-danger" : "badge badge-ok"}`}
                          >
                            {formatQty(b.qty_available, b.base_uom_code)}
                          </span>
                        </td>
                        <td className="num">{formatRate(b.avg_unit_cost)}</td>
                        <td className="num">{formatINR(b.total_value)}</td>
                        <td>
                          <button
                            className="secondary btn-sm"
                            onClick={() => void openLedger(b.item_id)}
                          >
                            View
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {selectedItemId !== null && (
              <div className="card">
                <h3>
                  Item Ledger —{" "}
                  {balances.find((b) => b.item_id === selectedItemId)?.item_name || selectedItemId}
                </h3>
                <div className="table-wrap">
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
                          <td className="num">{formatQty(m.qty)}</td>
                          <td className="num">{formatRate(m.unit_cost)}</td>
                          <td className="num">{formatINR(m.value)}</td>
                          <td className="num">
                            <strong>{formatQty(m.running_balance)}</strong>
                          </td>
                          <td>{m.notes}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "purchases" && (
          <div className="stack">
            <form className="card" onSubmit={handleCreatePurchase}>
              <h2>Record Purchase / GRN</h2>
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
                          {i.name} ({normalizeUnit(i.base_uom.code)})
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
              <h2>Recent Purchases</h2>
              {purchases.length === 0 ? (
                <div className="empty-state">No purchases recorded yet.</div>
              ) : (
                <div className="table-wrap">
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
                                  `${l.item.name}: ${formatQty(l.qty, l.uom.code)} (base ${formatQty(l.base_qty, l.item.base_uom.code)}) = ${formatINR(l.line_total)}`
                              )
                              .join(" | ")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </>
  );
}
