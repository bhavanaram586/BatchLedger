from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_database_url_normalization_for_cloud_postgres() -> None:
    s1 = Settings(DATABASE_URL="postgres://user:pass@host:5432/db")
    assert s1.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/db"

    s2 = Settings(DATABASE_URL="postgresql://user:pass@host:5432/db")
    assert s2.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/db"

    s3 = Settings(DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db")
    assert s3.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/db"


def test_spa_static_serving_does_not_shadow_api(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html><body>BatchLedger SPA</body></html>", encoding="utf-8")
    (tmp_path / "sw.js").write_text("// sw", encoding="utf-8")

    app = create_app(static_dir_override=str(tmp_path))
    client = TestClient(app)

    assert client.get("/").text == "<html><body>BatchLedger SPA</body></html>"
    assert client.get("/salesman").text == "<html><body>BatchLedger SPA</body></html>"
    assert client.get("/sw.js").text == "// sw"
    assert client.get("/api/nonexistent").status_code == 404
