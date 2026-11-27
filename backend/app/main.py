"""
FastAPI application entry point.

Why this is designed this way:
Keeps HTTP wiring minimal and routes under `/api` so the Vite frontend (and any
reverse proxy) can route API calls cleanly without path collisions.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import auth, billing, costing, dashboard, health, masters, payments, production, purchases, reports, sales, stock
from app.core.config import get_settings


def create_app(static_dir_override: str | None = None) -> FastAPI:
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

    static_dir = Path(static_dir_override if static_dir_override is not None else settings.STATIC_DIR)
    if settings.STATIC_DIR or static_dir_override:
        index_html = static_dir / "index.html"
        if index_html.is_file():
            assets_dir = static_dir / "assets"
            if assets_dir.is_dir():
                app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

            @app.get("/{full_path:path}", include_in_schema=False)
            def serve_spa(full_path: str) -> FileResponse:
                if full_path.startswith("api/"):
                    raise HTTPException(status_code=404, detail="Not Found")
                candidate = (static_dir / full_path).resolve()
                if full_path and candidate.is_file() and static_dir.resolve() in candidate.parents:
                    return FileResponse(candidate)
                return FileResponse(index_html)

    return app


app = create_app()
