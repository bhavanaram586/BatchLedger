# BatchLedger — Architecture & Business Decision Log

Maintained by: `bhavanaram586`  
Owned design decision: **Recipe + Pack-Size SKU Model** (splitting `recipes` from `skus` so adding a new pack size—such as a 500 g Murukku pack—is a pure data addition with its own pouch/carton packaging BOM, without duplicating dough recipes).

---

## Core Business & Ledger Decisions (Section 0.5B)

1. **Stock commitment timing (`OrderApproved` vs Dispatch):**
   - **Decision:** Reserve stock at `OrderApproved`.
   - **Justification:** Prevents two salesmen from being promised the same remaining 88 packets before evening dispatch. Screens display `On Hand`, `Reserved`, and `Available (On Hand − Reserved)`.
2. **Damaged pouches during production:**
   - **Decision:** Included in production run material cost (`pouches_consumed = good_packets + damaged_pouches`) and reported separately as wastage.
   - **Justification:** A torn pouch still consumes ₹2.50 of real inventory and cash, so omitting it would understate cost per good packet while hiding floor wastage.
3. **Price changes after an order is taken:**
   - **Decision:** Unit price is snapshotted on `sales_order_lines` when the order is created. Admin may override it before invoicing, with before/after values and a mandatory reason logged in `audit_log`.
   - **Justification:** Protects field commitments made to retailers while preserving controlled admin flexibility with an audit trail.
4. **Distributor credit limits:**
   - **Decision:** Soft warning on `OrderApproved` / `InvoicePosted` if `outstanding + new_invoice > party.credit_limit`.
   - **Justification:** Alerts the admin desk to overdue/over-limit risk without hard-blocking urgent dispatch decisions in relationship-driven FMCG trade.
5. **Offline order deduplication:**
   - **Decision:** Client-generated UUIDv4 (`client_uuid`) stored in IndexedDB outbox and enforced via a `UNIQUE` constraint on `sales_orders.client_uuid`.
   - **Justification:** Flaky rural 3G networks cause retries; idempotent `client_uuid` handling ensures resends return the existing order without creating duplicate stock reservations or invoices.
6. **Financial year invoice numbering:**
   - **Decision:** Series resets every Indian Financial Year (April 1 – March 31, e.g. `INV/2026-27/0001`), stored in `doc_sequences` and incremented under `SELECT ... FOR UPDATE`.
   - **Justification:** Statutory GST rules require unique, sequential FY-scoped invoice numbers; row-level locking prevents gaps or duplicates under concurrent billing.
7. **Negative stock policy:**
   - **Decision:** Never allowed. Any issue, dispatch, or negative adjustment pushing `on_hand < 0` aborts the transaction and reports the exact shortage quantity.
   - **Justification:** Physical bags of flour or packets of murukku cannot go below zero; blocking negative stock forces timely GRN/production entry and keeps books reconciled with the floor.
8. **Variance basis (raw materials vs yield vs packaging):**
   - **Decision:** Raw materials compare `actual_issued` vs `recipe_qty × batches`; yield compares `actual_good_packets` vs `expected_packets × batches`; packaging compares `actual_used` vs `actual_good_output` (1 pouch/good packet, cartons = `good ÷ packets_per_carton`) with damaged pouches reported separately. Flagged strictly when `|variance| > tolerance` (default `3%`; `3.00%` is not flagged).
   - **Justification:** Packaging is consumed per packed unit rather than theoretical batch dough, so tying packaging variance to actual good output isolates real pouch/carton waste from dough yield variance.
9. **Overhead allocation:**
   - **Decision:** Direct run overheads charge 100% to that run; monthly overheads allocate across runs proportionally by **kg of good output**.
   - **Justification:** Frying gas, oil heating, and floor labour scale with dough/frying weight (kg), not packet count (100 × 500 g packs take similar frying energy to 250 × 200 g packs).
10. **Ledger corrections:**
    - **Decision:** Append-only ledger. Posted invoices are cancelled only via `credit_notes`; stock discrepancies via `StockAdjusted` with a mandatory reason; edits to runs/prices logged in `audit_log`. Nothing is deleted or silently overwritten.
    - **Justification:** Preserves a tamper-evident trail required by external auditors and GST compliance.

---

## Stack & Owned Design Decision Justification

- **PostgreSQL 16 + SQLAlchemy 2.x + `Decimal`/`NUMERIC`:** Movement-ledger integrity and row-level locking (`SELECT ... FOR UPDATE`) eliminate floating-point drift and race conditions.
- **React + Vite + TypeScript PWA:** Enables sub-60-second mobile order entry with an IndexedDB outbox for offline salesman visits without app-store friction.
- **Python 3.12 + FastAPI + WeasyPrint + openpyxl:** Clean `services/` layer separation plus native PDF/Excel generation for GST invoices and auditor reports.
- **Recipe + Pack-Size SKU Split (`recipes` + `skus`):** Decouples bulk dough formulation (`40 kg` output/batch) from finished pack formats (`200 g`, `500 g`), making new pack sizes a zero-code data addition.
