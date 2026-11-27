"""
FastAPI application entry point.

Why this is designed this way:
Keeps HTTP wiring minimal and routes under `/api` so the Vite frontend (and any
reverse proxy) can route API calls cleanly without path collisions.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, billing, costing, dashboard, health, masters, payments, production, purchases, reports, sales, stock
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.APP_NAME, version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(masters.router, prefix="/api")
    app.include_router(stock.router, prefix="/api")
    app.include_router(purchases.router, prefix="/api")
    app.include_router(production.router, prefix="/api")
    app.include_router(sales.router, prefix="/api")
    app.include_router(billing.router, prefix="/api")
    app.include_router(payments.router, prefix="/api")
    app.include_router(costing.router, prefix="/api")
    app.include_router(reports.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    return app


app = create_app()
