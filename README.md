# BatchLedger

## Demo & Access
- **Demo video (under 8 min):** https://youtu.be/zVq2ynRXom8
- **Run locally:** `docker compose up --build`, then open http://localhost:5173
- **Test logins:**

| Role | Username | Password | Scope |
|---|---|---|---|
| `salesman` | `salesman.a` | `Salesman@123` | Own customers (`Retailer A`), quick order, offline queue, own orders & sales |
| `salesman` | `salesman.b` | `Salesman@123` | Own customers (`Distributor B`), quick order, offline queue, own orders & sales |
| `admin` | `admin` | `Admin@123` | Orders inbox, approvals/reservations, GST invoices, PDF/WhatsApp, FEFO dispatch, credit notes, payments, masters |
| `production` | `production` | `Prod@123` | Purchases/GRN, stock & ledger, production runs (live variance), overheads & costing, production plan |
| `auditor` | `auditor` | `Audit@123` | Strictly read-only: all 7 reports, GSTR-1/3B, Excel/CSV/PDF/Tally XML exports |
| `owner` | `owner` | `Owner@123` | Executive dashboard (alerts, packet costing, shortages, ledger health) + read-only reports |

- **Note:** first build may take a few minutes.

---

**Author:** `bhavanaram586`  
**Owned Design Decision:** **Recipe + Pack-Size SKU Model** (`recipes` for bulk dough formulation in kg separated from `skus` for pack weight, pouch/carton BOM, shelf life, and selling price).

An integrated production, movement-ledger inventory, GST billing, costing, and offline-capable field-sales PWA built for a Tamil Nadu snack manufacturer.

---

## Built With
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL 16 (`NUMERIC` decimal precision + `SELECT ... FOR UPDATE`), WeasyPrint PDF, `openpyxl` Excel exports
- **Frontend:** React 18, TypeScript, Vite PWA, IndexedDB offline outbox
- **AI Use Note:** Built with the help of an AI coding assistant (Antigravity). Design decisions are documented in [docs/DECISIONS.md](docs/DECISIONS.md), and I can explain and modify every part.

---

## Why This Stack
Ledger and GST accuracy require a relational database with `NUMERIC` decimal arithmetic and row-level transaction locks (PostgreSQL 16 + SQLAlchemy 2.x), eliminating floating-point drift and concurrent overselling. A React + TypeScript + Vite PWA gives field salesmen sub-60-second mobile order capture with an IndexedDB outbox in weak-signal areas without app-store installs, while Python provides mature PDF (WeasyPrint) and Excel (`openpyxl`) tooling for tax invoices and external auditor exports.

---

## Quick Start (`docker compose up`)

```bash
docker compose up --build
```

Docker Compose starts `db` (PostgreSQL 16), `api` (FastAPI, auto-running `alembic upgrade head` and `python -m app.seed`), and `web` (Vite PWA):
- **Web UI:** `http://localhost:5173`
- **API Docs / Health:** `http://localhost:8000/docs` · `http://localhost:8000/api/health`

### Running Tests Locally
```bash
# Backend (43 pytest tests including test_benchmark.py)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend (Vitest offline queue + TypeScript + Vite PWA build)
cd frontend
npm test
npm run build
```

---

## Feature Checklist (Must / Should / Stretch)

### Must-Have
- [x] Server-side RBAC enforced on every endpoint (`salesman`, `admin`, `production`, `auditor`, `owner`) + `httpOnly` JWT cookie + `bcrypt`
- [x] Append-only `stock_movements` ledger (`SUM(qty_in - qty_out)`), locked `stock_balances` + `/api/stock/reconcile`
- [x] Negative stock strictly blocked inside DB transactions with exact shortage reported
- [x] Moving weighted average valuation (`NUMERIC(14, 6)`) on every GRN/issue + UoM conversions (`kg↔g`, `l↔ml`, item-specific `ctn↔pkt`)
- [x] Recipe + Pack-Size SKU split (adding a 500 g pack is a data-only change sharing `REC-MURUKKU`)
- [x] Production run with atomic raw/packing issue, 3% strict variance engine (`|var| > 3%`), damaged pouches as cost + wastage, FG batch & expiry
- [x] Salesman mobile order flow (`< 1 min`), `client_uuid` idempotency, Admin inbox with `On Hand / Reserved / Available` & batch production suggestion
- [x] GST invoices (state `33` CGST+SGST vs IGST, `ROUND_HALF_UP`, FY `doc_sequences` `INV/2026-27/0001`), immutable invoices, credit notes, `audit_log`
- [x] FEFO batch dispatch, payments + allocations, outstanding & `0–30 / 31–60 / 61–90 / 90+` ageing, overheads & WA costing
- [x] End-to-end `tests/test_benchmark.py` passing all Section 6 assertions

### Should-Have
- [x] PWA offline IndexedDB outbox + `queued (n)` indicator + Vitest queue tests
- [x] FIFO comparison column in costing report (`₹30.90/pkt` vs WA `₹31.14/pkt`)
- [x] All 7 auditor reports with date-range filter + Excel (`.xlsx`), CSV, and PDF exports + GSTR-1 (B2B + HSN) & GSTR-3B `3.1(a)`
- [x] Owner dashboard with low-stock, variance, shortage, and reconciliation alerts
- [x] Invoice PDF + WhatsApp share link (`https://wa.me/?text=...`)
- [x] Credit-limit warning on approval (`existing_outstanding + order_total > credit_limit`)

### Stretch
- [x] Production planning from pending orders (`GET /api/production/plan`) with raw/packing material rollup
- [x] TallyPrime Sales Voucher XML export (`GET /api/reports/tally-xml`)
- [x] Tamil (`தமிழ் / English`) label toggle on Production Floor UI
- [x] GST E-Invoice NIC v1.1 JSON mock (`GET /api/billing/invoices/{id}/einvoice-json`)

---

## Key Assumptions & Business Rules

1. **Opening FG Cost:** Opening `50` packets of `Murukku 200 g` are valued at `₹30.00/pkt` (`₹1,500.00`) in `OPENING-BATCH-01`.
2. **Overhead Allocation:** Direct run overheads (`production_run_id` set) charge 100% to that run. Monthly overheads (`production_run_id IS NULL`) allocate across that month's runs proportionally by **kg of good output** (`good_packets × pack_size_g / 1000`), because frying gas, oil heating, and labour scale with dough weight rather than packet count.
3. **Variance Basis:**
   - *Raw materials:* `(actual_issued − recipe_qty × batches) / (recipe_qty × batches)`
   - *Yield:* `(good_packets − expected_packets × batches) / (expected_packets × batches)`
   - *Packaging:* Measured against `actual good_packets` (`1` pouch per good packet; cartons = `good_packets / packets_per_carton`), while damaged pouches (`6`) are included in material consumed cost and reported separately as wastage.
   - *Tolerance:* Flagged strictly when `|variance| > tolerance` (default `3.00%`; exact `3.00%` is not flagged).
4. **Rounding & Precision:** Quantities stored at `NUMERIC(14, 4)`, moving weighted-average rates at `NUMERIC(14, 6)` (preserving `₹43.125000/kg` exactly), currency totals at `NUMERIC(14, 2)` using `ROUND_HALF_UP` per invoice line, and batch suggestions via `ROUND_CEILING`.
5. **HSN & Shelf Life:** `Murukku 200 g` defaults to HSN `21069099` (GST `5%`) and `90`-day shelf life, both configurable per item/SKU.
6. **Known Gaps:**
   - *Windows WeasyPrint DLLs:* Native Windows lacks GTK3/Pango shared libraries (`libgobject-2.0-0`), so `pdf.py` falls back to a pure-Python PDF 1.4 writer locally on Windows while Linux Docker (`backend/Dockerfile`) runs full WeasyPrint HTML→PDF.
   - *Credit Note Granularity:* `credit_notes` adjusts posted invoices by `proportion` (`0 < p <= 1`) rather than per-line SKU quantities.
   - *Test DB Default:* `pytest` defaults to SQLite `:memory:` unless `TEST_DATABASE_URL` points to PostgreSQL 16.
   - *Tally & E-Invoice:* Tally XML exports accounting ledger vouchers without item inventory sub-entries; E-Invoice JSON is an offline NIC v1.1 simulation.

---

## Benchmark Verification Results (Section 6)

All 9 benchmark steps were executed end-to-end through the Python `services/` layer in [test_benchmark.py](backend/tests/test_benchmark.py) with **zero differences** from expected values:

| Check | Expected (Brief Sec 6) | BatchLedger Output | Match |
|---|---|---|---|
| Flour avg rate after 60 kg @ ₹45 | `(100×42 + 60×45)/160 = ₹43.125/kg` | `₹43.125000/kg` | Exact |
| Flour closing | `120 kg` | `120.0000 kg` | Exact |
| Oil closing | `19.5 l` | `19.5000 l` | Exact |
| Spice closing | `3.8 kg` | `3.8000 kg` | Exact |
| Pouches closing | `306` | `306.0000` | Exact |
| Cartons closing | `21` | `21.0000` | Exact |
| FG after run | `238` | `238.0000` | Exact |
| FG after Retailer A dispatch | `88` | `88.0000` | Exact |
| Yield variance | `−6.00%`, flagged | `-6.00%`, `yield_flagged=True` | Exact |
| Oil variance | `+5.00%`, flagged | `5.00%`, `is_flagged=True` | Exact |
| Retailer A invoice | `7,500.00 + 187.50 CGST + 187.50 SGST = 7,875.00` | `7500.00 + 187.50 + 187.50 = 7875.00` | Exact |
| Retailer A outstanding | `3,875.00` | `3875.00` | Exact |
| Distributor B shortage / IGST | `32` pkts short; `6,000 + 300 IGST = 6,300` | `32.0000` short (`1` batch); `6000.00 + 300.00 = 6300.00` | Exact |

### Cost per Packet Breakdown (Murukku 200 g — Run 1, 188 Good Packets)

| Component | Calculation | Weighted Avg (Books) | FIFO Comparison |
|---|---|---|---|
| Flour (40 kg) | `40 × 43.125` (WA) vs `40 × 42.00` (FIFO) | `₹1,725.00` | `₹1,680.00` |
| Cooking Oil (10.5 l) | `10.5 × 140` | `₹1,470.00` | `₹1,470.00` |
| Salt & Spice (1.2 kg) | `1.2 × 200` | `₹240.00` | `₹240.00` |
| Pouches (194 pcs incl. 6 damaged) | `194 × 2.50` | `₹485.00` | `₹485.00` |
| Cartons (9 pcs) | `9 × 15` | `₹135.00` | `₹135.00` |
| Labour + Gas/Power | `1,200 + 600` | `₹1,800.00` | `₹1,800.00` |
| **Run Total** | | **`₹5,855.00`** | **`₹5,810.00`** |
| **Cost per Good Packet** | `÷ 188` | **`₹31.14`** | **`₹30.90`** |
| **Margin vs ₹50 Selling Price** | `50.00 − 31.14` | **`₹18.86 (37.7%)`** | `₹19.10 (38.2%)` |

*Note: Weighted average is the books valuation method under AS-2 / Ind AS 2; FIFO is reported alongside for cost-trend comparison.*
