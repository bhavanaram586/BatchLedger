from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}


def test_seed_is_idempotent(db_session) -> None:
    from sqlalchemy import func, select
    from app.models.auth import Role, User
    from app.seed import seed_roles_and_users

    seed_roles_and_users(db_session)
    role_count = db_session.scalar(select(func.count(Role.id)))
    user_count = db_session.scalar(select(func.count(User.id)))
    assert role_count == 5
    assert user_count == 6


def test_login_sets_httponly_cookie_and_returns_user(client: TestClient) -> None:
    resp = client.post("/api/auth/login", json={"username": "salesman.a", "password": "Salesman@123"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "salesman.a"
    assert data["role"]["name"] == "salesman"
    assert "batchledger_access_token" in resp.cookies

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["username"] == "salesman.a"


def test_invalid_login_rejected(client: TestClient) -> None:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


def test_unauthenticated_me_rejected(client: TestClient) -> None:
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


def test_server_side_rbac_blocks_non_admin_from_users_list(client: TestClient) -> None:
    for username, pwd in [
        ("salesman.a", "Salesman@123"),
        ("production", "Prod@123"),
        ("auditor", "Audit@123"),
    ]:
        client.post("/api/auth/login", json={"username": username, "password": pwd})
        resp = client.get("/api/auth/users")
        assert resp.status_code == 403, f"Expected 403 for {username}, got {resp.status_code}"

    for username, pwd in [("admin", "Admin@123"), ("owner", "Owner@123")]:
        client.post("/api/auth/login", json={"username": username, "password": pwd})
        resp = client.get("/api/auth/users")
        assert resp.status_code == 200
        assert len(resp.json()) == 6


def test_logout_clears_session(client: TestClient) -> None:
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert client.get("/api/auth/me").status_code == 200
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 204
    assert client.get("/api/auth/me").status_code == 401
