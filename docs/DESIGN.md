# BatchLedger — Architecture & Design Note

**Owner:** `bhavanaram586` · **Core Pattern:** Event-driven movement ledger + Recipe/Pack-Size SKU split

## 1. Two Business Loops Meeting at Finished-Goods Stock

1. **Production Loop (Floor → FG Stock):** `Purchase/GRN` (`GoodsReceived`) adds raw/packing stock and updates Moving Weighted Average cost (`NUMERIC(14, 6)`). `ProductionRun` (`MaterialIssued` + `OutputRecorded`) atomically deducts raw materials and pouches (`good + damaged`), creates a dated `Batch` (`expiry = mfg + 90d`), credits FG stock, flags `|variance| > 3%`, and absorbs direct + kg-allocated monthly overheads into packet cost (`₹31.14/pkt` WA vs `₹30.90/pkt` FIFO).
2. **Sales Loop (Field → Cash):** `SalesOrder` (`OrderPlaced` via online or IndexedDB offline outbox with `client_uuid` idempotency) → Admin checks `Available = On Hand − Reserved` (`OrderApproved` locks `qty_reserved` or triggers partial/hold + batch suggestion) → `InvoicePosted` (immutable, FY-locked `INV/2026-27/0001`, line-level `ROUND_HALF_UP` CGST+SGST or IGST) → `GoodsDispatched` (FEFO `ORDER BY expiry_date ASC`) → `PaymentReceived` (`PaymentAllocation` + ageing `0–30 / 31–60 / 61–90 / 90+`).

## 2. Owned Design Decision: Recipe + Pack-Size SKU Split

`recipes` models dough/snack formulation in bulk weight (`REC-MURUKKU`: `40 kg` output/batch from flour `40 kg`, oil `10 l`, spice `1.2 kg`). `skus` links a finished item to a `recipe_id` and adds pack-specific parameters (`pack_size_g`, `pouch_item_id`, `carton_item_id`, `packets_per_carton`, `selling_price`, `shelf_life_days`). Expected yield (`(output_qty_kg × 1000) / pack_size_g`) is derived dynamically—so launching a **500 g** Murukku pack (`80` pkts/batch) is a pure data insert without duplicating recipes.

## 3. Entity-Relationship Diagram

```mermaid
erDiagram
    roles ||--o{ users : assigns
    users ||--o{ parties : manages
    uoms ||--o{ uom_conversions : converts
    uoms ||--o{ items : base_uom
    items ||--o{ uom_conversions : item_rule
    recipes ||--o{ recipe_lines : uses_raw
    items ||--o{ recipe_lines : raw_item
    recipes ||--o{ skus : yields_pack
    items ||--|| skus : finished_sku
    items ||--o{ skus : packing_bom
    parties ||--o{ customer_prices : special_rate
    price_lists ||--o{ price_list_items : prices
    parties ||--o{ purchases : supplies
    purchases ||--o{ purchase_lines : grn_lines
    skus ||--o{ production_runs : manufactures
    production_runs ||--o{ production_issues : consumes
    production_runs ||--|| production_outputs : produces
    production_runs ||--o{ overheads : direct_oh
    production_runs ||--o{ batches : creates_batch
    items ||--o{ stock_movements : ledger
    items ||--|| stock_balances : locked_cache
    parties ||--o{ sales_orders : orders
    sales_orders ||--o{ sales_order_lines : order_lines
    sales_orders ||--o{ invoices : bills
    invoices ||--o{ invoice_lines : tax_lines
    invoices ||--o{ credit_notes : reverses
    sales_orders ||--o{ dispatches : ships
    dispatches ||--o{ dispatch_lines : fefo_batches
    batches ||--o{ dispatch_lines : deducts
    parties ||--o{ payments : pays
    payments ||--o{ payment_allocations : settles
    invoices ||--o{ payment_allocations : settled
```

## 4. Integrity, Locking & Precision Guarantees

- **No Direct Balance Edits:** `stock_balances` is updated exclusively inside the same DB transaction as `stock_movements` under `SELECT ... FOR UPDATE`; `/api/stock/reconcile` verifies `qty_on_hand == SUM(stock_movements.qty)` across every item.
- **No Negative Stock:** `record_movement` and `dispatch_order` abort with `409 Conflict` and exact shortage before committing if any issue or dispatch drops `on_hand < 0`.
- **Gap-Free FY Numbering:** `doc_sequences` locks `(doc_type, fy_label)` with `SELECT ... FOR UPDATE` and resets each April 1 (`INV/2026-27/0001`).
- **Immutability & Audit:** Posted invoices expose no `PUT`/`DELETE` routes; reversals use `credit_notes`, and sensitive changes (price overrides, invoices, dispatches, credit notes, payments) write JSON before/after records to `audit_log`.
- **No Floats:** All domain math uses Python `Decimal`, PostgreSQL `NUMERIC`, and string-serialized decimals on JSON APIs.
