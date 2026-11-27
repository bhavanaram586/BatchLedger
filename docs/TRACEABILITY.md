# BatchLedger — Requirement Traceability Matrix

| Brief Ref | Requirement | Implementation (File / Endpoint / Screen) | Verification Test | Status |
|---|---|---|---|---|
| **Sec 2** | Docker Compose (`db`, `api`, `web`) + auto migrate & seed | `docker-compose.yml`, `backend/entrypoint.sh` | Manual / Docker build | `DONE` (Phase 1) |
| **Sec 2** | Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2 | `backend/pyproject.toml`, `backend/app/core/db.py`, `backend/alembic/` | `pytest tests/test_auth_rbac.py` | `DONE` (Phase 1) |
| **Sec 3** | 5 roles (`salesman`, `admin`, `production`, `auditor`, `owner`) enforced server-side | `backend/app/core/deps.py` (`require_roles`), `backend/app/models/auth.py` | `test_server_side_rbac_blocks_non_admin_from_users_list` | `DONE` (Phase 1) |
| **Sec 3** | Seeded test logins per role (`salesman.a`, `salesman.b`, `admin`, `production`, `auditor`, `owner`) | `backend/app/seed.py` | `test_seed_is_idempotent` | `DONE` (Phase 1) |
| **Sec 3** | JWT httpOnly cookie + bcrypt auth + frontend role routes | `backend/app/api/routes/auth.py`, `frontend/src/auth/AuthContext.tsx` | `test_login_sets_httponly_cookie_and_returns_user` | `DONE` (Phase 1) |
| **Sec 4 / 5.1** | `uoms`, `uom_conversions`, `items`, `recipes`, `recipe_lines`, `skus`, `parties`, `price_lists` | `backend/app/models/masters.py`, `services/uom.py`, `services/bom.py`, `api/routes/masters.py`, `frontend/src/pages/admin/MastersPage.tsx` | `tests/test_uom.py`, `tests/test_masters.py` | `DONE` (Phase 2) |
| **Sec 4 / 5.2** | `stock_movements`, `stock_balances` reconciliation, `purchases`, moving weighted average | `backend/app/models/stock.py`, `services/stock.py`, `services/purchases.py`, `api/routes/stock.py`, `api/routes/purchases.py`, `frontend/src/pages/production/ProductionPage.tsx` | `tests/test_stock.py` | `DONE` (Phase 3) |
| **Sec 4 / 5.3** | `production_runs`, `production_issues`, `production_outputs`, `batches`, 3% variance engine | `backend/app/models/production.py`, `services/production.py`, `api/routes/production.py`, `frontend/src/pages/production/ProductionPage.tsx` | `tests/test_production.py` | `DONE` (Phase 4) |
| **Sec 4 / 5.4 / 8** | Salesman order entry, admin inbox, reservation, shortage/backorder + batch suggestion | `backend/app/models/sales.py`, `services/sales.py`, `api/routes/sales.py`, `frontend/src/pages/salesman/SalesmanPage.tsx`, `frontend/src/pages/admin/AdminPage.tsx` | `tests/test_sales.py` | `DONE` (Phase 5) |
| **Sec 4 / 5.4** | GST invoice (`ROUND_HALF_UP`, CGST+SGST/IGST), FY `doc_sequences`, WeasyPrint PDF, FEFO dispatch, `credit_notes`, `audit_log` | `backend/app/models/billing.py`, `services/gst.py`, `services/dispatch.py`, `services/pdf.py`, `services/audit.py`, `api/routes/billing.py`, `frontend/src/pages/admin/AdminPage.tsx` | `tests/test_gst.py` | `DONE` (Phase 6) |
| **Sec 4 / 5.4** | `payments`, `payment_allocations`, customer outstanding & ageing (0-30, 31-60, 61-90, 90+) | Planned: `models/payments.py`, `services/payments.py` | Planned: `tests/test_payments.py` | `PENDING` (Phase 7) |
| **Sec 5.5** | `overheads`, weighted-avg costing + FIFO comparison | Planned: `services/costing.py` | Planned: `tests/test_costing.py` | `PENDING` (Phase 8) |
| **Sec 7 / 8** | All 7 reports + Excel/CSV/PDF exports + GSTR-1/3B + read-only Auditor screen | Planned: `services/reports.py`, Auditor UI | Planned: `tests/test_reports.py` | `PENDING` (Phase 9) |
| **Sec 8** | Owner dashboard + low-stock/variance/shortage alerts | Planned: Owner UI & dashboard API | Planned: `tests/test_dashboard.py` | `PENDING` (Phase 10) |
| **Sec 2 / 8** | PWA offline IndexedDB outbox + `client_uuid` idempotency | Planned: `frontend/src/offline/`, Vitest + pytest | Planned: `test_idempotency.py` + Vitest | `PENDING` (Phase 11) |
| **Sec 6** | Full benchmark seed + end-to-end assertions | Planned: `backend/app/seed.py`, `tests/test_benchmark.py` | Planned: `tests/test_benchmark.py` | `PENDING` (Phase 12) |
| **Sec 8 / 9** | Stretch: planning from pending orders, Tally XML, Tamil UI toggle, e-invoice JSON mock | Gated behind green Phase 12 benchmark | Planned: Stretch tests | `PENDING` (Phase 13) |
| **Sec 10** | Final `README.md`, `DESIGN.md` (<=2 pages + ER), <=8 min demo script | Planned: `README.md`, `docs/DESIGN.md`, `docs/DEMO_SCRIPT.md` | Review | `PENDING` (Phase 14) |
