import React, { useEffect, useState } from "react";
import { apiFetch } from "../../api/client";
import { formatError, formatINR, formatQty } from "../../utils/format";

interface Uom {
  id: number;
  code: string;
  name: string;
  category: string;
}

interface Item {
  id: number;
  sku_code: string;
  name: string;
  item_type: string;
  hsn_code: string;
  gst_rate: string;
  reorder_level: string;
  tolerance_pct: string;
  base_uom: Uom;
}

interface RecipeLine {
  id: number;
  qty_per_batch: string;
  item: Item;
}

interface Recipe {
  id: number;
  code: string;
  name: string;
  output_qty_kg: string;
  lines: RecipeLine[];
}

interface Sku {
  id: number;
  pack_size_g: string;
  packets_per_carton: number;
  selling_price: string;
  shelf_life_days: number;
  expected_packets_per_batch: string;
  finished_item: Item;
  recipe: Recipe;
  pouch_item: Item;
  carton_item: Item;
}

interface Party {
  id: number;
  name: string;
  party_type: string;
  customer_segment: string | null;
  gstin: string;
  state_code: string;
  state_name: string;
  credit_limit: string | null;
}

type Tab = "items" | "recipes_skus" | "parties" | "uom_calc";

export function MastersContent() {
  const [tab, setTab] = useState<Tab>("recipes_skus");
  const [uoms, setUoms] = useState<Uom[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [skus, setSkus] = useState<Sku[]>([]);
  const [parties, setParties] = useState<Party[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [skuCode, setSkuCode] = useState("");
  const [itemName, setItemName] = useState("");
  const [itemType, setItemType] = useState("RAW");
  const [baseUomId, setBaseUomId] = useState<number>(1);
  const [hsnCode, setHsnCode] = useState("");
  const [gstRate, setGstRate] = useState("5.00");

  const [convQty, setConvQty] = useState("1");
  const [convFrom, setConvFrom] = useState("kg");
  const [convTo, setConvTo] = useState("g");
  const [convResult, setConvResult] = useState<string | null>(null);

  async function loadAll() {
    try {
      const [u, i, r, s, p] = await Promise.all([
        apiFetch<Uom[]>("/masters/uoms"),
        apiFetch<Item[]>("/masters/items"),
        apiFetch<Recipe[]>("/masters/recipes"),
        apiFetch<Sku[]>("/masters/skus"),
        apiFetch<Party[]>("/masters/parties"),
      ]);
      setUoms(u);
      if (u.length > 0 && baseUomId === 1) {
        setBaseUomId(u[0].id);
      }
      setItems(i);
      setRecipes(r);
      setSkus(s);
      setParties(p);
    } catch (err) {
      setError(formatError(err, "Failed to load masters"));
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function handleCreateItem(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/masters/items", {
        method: "POST",
        body: JSON.stringify({
          sku_code: skuCode,
          name: itemName,
          item_type: itemType,
          base_uom_id: baseUomId,
          hsn_code: hsnCode,
          gst_rate: gstRate,
        }),
      });
      setSkuCode("");
      setItemName("");
      setHsnCode("");
      await loadAll();
    } catch (err) {
      setError(formatError(err, "Failed to create item"));
    }
  }

  async function handleConvert(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setConvResult(null);
    try {
      const res = await apiFetch<{ converted_qty: string }>("/masters/uoms/convert", {
        method: "POST",
        body: JSON.stringify({ qty: convQty, from_code: convFrom, to_code: convTo }),
      });
      setConvResult(`${formatQty(convQty, convFrom)} = ${formatQty(res.converted_qty, convTo)}`);
    } catch (err) {
      setError(formatError(err, "Conversion error"));
    }
  }

  return (
    <div className="stack">
      <div className="tabs" style={{ marginBottom: 0 }}>
        <button
          className={tab === "recipes_skus" ? "" : "secondary"}
          onClick={() => setTab("recipes_skus")}
        >
          Recipes &amp; Pack SKUs
        </button>
        <button className={tab === "items" ? "" : "secondary"} onClick={() => setTab("items")}>
          Items ({items.length})
        </button>
        <button className={tab === "parties" ? "" : "secondary"} onClick={() => setTab("parties")}>
          Parties ({parties.length})
        </button>
        <button
          className={tab === "uom_calc" ? "" : "secondary"}
          onClick={() => setTab("uom_calc")}
        >
          UoM Converter
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {tab === "recipes_skus" && (
        <div className="stack">
          <div className="card">
            <h2>Dough Recipes</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Recipe</th>
                    <th>Batch Output</th>
                    <th>Ingredients / Batch</th>
                  </tr>
                </thead>
                <tbody>
                  {recipes.map((r) => (
                    <tr key={r.id}>
                      <td>{r.code}</td>
                      <td>{r.name}</td>
                      <td className="num">{formatQty(r.output_qty_kg, "kg")}</td>
                      <td>
                        {r.lines
                          .map((l) => `${l.item.name}: ${formatQty(l.qty_per_batch, l.item.base_uom.code)}`)
                          .join(" | ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>Pack-Size SKUs (Recipe + Packaging BOM)</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Finished SKU</th>
                    <th>Recipe</th>
                    <th>Pack Size</th>
                    <th>Expected / Batch</th>
                    <th>Pouch &amp; Carton</th>
                    <th>Price</th>
                    <th>Shelf Life</th>
                  </tr>
                </thead>
                <tbody>
                  {skus.map((s) => (
                    <tr key={s.id}>
                      <td>{s.finished_item.name}</td>
                      <td>{s.recipe.name}</td>
                      <td className="num">{formatQty(s.pack_size_g, "g")}</td>
                      <td className="num">
                        <strong>{formatQty(s.expected_packets_per_batch, "pkt")}</strong>
                      </td>
                      <td>
                        1× {s.pouch_item.name}, 1/{s.packets_per_carton}× {s.carton_item.name}
                      </td>
                      <td className="num">{formatINR(s.selling_price)}</td>
                      <td className="num">{s.shelf_life_days} days</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "items" && (
        <div className="stack">
          <div className="card">
            <h2>Items Master</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Name</th>
                    <th>Type</th>
                    <th>Base UoM</th>
                    <th>HSN</th>
                    <th>GST %</th>
                    <th>Reorder</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((it) => (
                    <tr key={it.id}>
                      <td>{it.sku_code}</td>
                      <td>{it.name}</td>
                      <td>
                        <span className="badge badge-neutral">{it.item_type}</span>
                      </td>
                      <td>{it.base_uom.code}</td>
                      <td>{it.hsn_code}</td>
                      <td className="num">{formatQty(it.gst_rate)}%</td>
                      <td className="num">{formatQty(it.reorder_level, it.base_uom.code)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <form className="card" onSubmit={handleCreateItem}>
            <h3>Add Item</h3>
            <div className="grid-row">
              <label>
                SKU Code
                <input value={skuCode} onChange={(e) => setSkuCode(e.target.value)} required />
              </label>
              <label>
                Name
                <input value={itemName} onChange={(e) => setItemName(e.target.value)} required />
              </label>
              <label>
                Type
                <select value={itemType} onChange={(e) => setItemType(e.target.value)}>
                  <option value="RAW">RAW</option>
                  <option value="PACKING">PACKING</option>
                  <option value="FINISHED">FINISHED</option>
                </select>
              </label>
              <label>
                Base UoM
                <select value={baseUomId} onChange={(e) => setBaseUomId(Number(e.target.value))}>
                  {uoms.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.code} ({u.name})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                HSN
                <input value={hsnCode} onChange={(e) => setHsnCode(e.target.value)} />
              </label>
              <label>
                GST %
                <input value={gstRate} onChange={(e) => setGstRate(e.target.value)} />
              </label>
            </div>
            <button type="submit">Add Item</button>
          </form>
        </div>
      )}

      {tab === "parties" && (
        <div className="card">
          <h2>Customers &amp; Suppliers</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Segment</th>
                  <th>GSTIN</th>
                  <th>State</th>
                  <th>Credit Limit</th>
                </tr>
              </thead>
              <tbody>
                {parties.map((p) => (
                  <tr key={p.id}>
                    <td>{p.name}</td>
                    <td>{p.party_type}</td>
                    <td>{p.customer_segment || "-"}</td>
                    <td>{p.gstin || "-"}</td>
                    <td>
                      {p.state_name} ({p.state_code})
                    </td>
                    <td className="num">{p.credit_limit ? formatINR(p.credit_limit) : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "uom_calc" && (
        <form className="card" onSubmit={handleConvert}>
          <h2>UoM Conversion Tester</h2>
          <div className="grid-row">
            <label>
              Qty
              <input value={convQty} onChange={(e) => setConvQty(e.target.value)} required />
            </label>
            <label>
              From
              <select value={convFrom} onChange={(e) => setConvFrom(e.target.value)}>
                {uoms.map((u) => (
                  <option key={u.id} value={u.code}>
                    {u.code}
                  </option>
                ))}
              </select>
            </label>
            <label>
              To
              <select value={convTo} onChange={(e) => setConvTo(e.target.value)}>
                {uoms.map((u) => (
                  <option key={u.id} value={u.code}>
                    {u.code}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button type="submit">Convert</button>
          {convResult && (
            <p className="num" style={{ fontWeight: 700, marginBottom: 0 }}>
              {convResult}
            </p>
          )}
        </form>
      )}
    </div>
  );
}

export function MastersPage() {
  return <MastersContent />;
}
