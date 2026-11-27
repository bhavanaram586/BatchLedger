"""
Pytest fixtures for FastAPI + SQLAlchemy tests.

Why this is designed this way:
Supports running against a real PostgreSQL instance via `TEST_DATABASE_URL` (for CI
and Docker verification) while defaulting to an isolated SQLite database locally so
domain and RBAC tests execute in milliseconds without external daemon dependencies.
"""

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base
from app.core.deps import get_db
from app.main import create_app
from app.seed import seed_roles_and_users

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    if TEST_DATABASE_URL:
        engine = create_engine(TEST_DATABASE_URL, future=True)
    else:
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with TestingSessionLocal() as session:
        seed_roles_and_users(session)
        yield session
        session.close()

    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
