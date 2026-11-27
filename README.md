# BatchLedger

An integrated production, movement-ledger inventory, GST billing, and field-sales PWA built for a Tamil Nadu snack manufacturer.

## Why This Stack
Ledger and GST accuracy require a relational database with `NUMERIC` decimal arithmetic and row-level transaction locks (PostgreSQL 16 + SQLAlchemy 2.x), avoiding floating-point drift and race conditions. A React + Vite PWA lets field salesmen capture orders offline in weak-signal areas without app-store installs, while Python provides mature PDF (WeasyPrint) and Excel (`openpyxl`) tooling for GST invoices and auditor reports.

## Quick Start (`docker compose up`)
```bash
docker compose up --build
```
- API: `http://localhost:8000` (`/api/health`)
- Web UI: `http://localhost:5173`

## Seeded Test Logins (Phase 1)

| Username | Password | Role |
|---|---|---|
| `salesman.a` | `Salesman@123` | `salesman` |
| `salesman.b` | `Salesman@123` | `salesman` |
| `admin` | `Admin@123` | `admin` |
| `production` | `Prod@123` | `production` |
| `auditor` | `Audit@123` | `auditor` |
| `owner` | `Owner@123` | `owner` |

## Current Progress
- **Phase 1 (Complete):** Repo skeleton, Docker Compose (`db`, `api`, `web`), Alembic initial migration, JWT `httpOnly` cookie auth with `bcrypt`, server-side RBAC, idempotent role/user seed, React role-routed PWA skeleton, `docs/DECISIONS.md`, `docs/TRACEABILITY.md`.
