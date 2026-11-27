"""
Idempotent database seed script.

Why this is designed this way:
Runs automatically on `docker compose up` without duplicating roles or users,
ensuring every test login (`salesman.a`, `salesman.b`, `admin`, `production`,
`auditor`, `owner`) is immediately available after migrations.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.auth import Role, User

ROLES_SEED: list[tuple[str, str]] = [
    ("salesman", "Field salesman: own customers and orders"),
    ("admin", "Admin desk: approvals, invoices, dispatch, payments, masters"),
    ("production", "Production floor: purchases/GRN, raw/packing stock, production runs"),
    ("auditor", "External auditor: read-only access to all reports and exports"),
    ("owner", "Factory owner: executive dashboard and read-only access across modules"),
]

USERS_SEED: list[tuple[str, str, str, str]] = [
    ("salesman.a", "Salesman@123", "Karthik (Salesman A)", "salesman"),
    ("salesman.b", "Salesman@123", "Muthu (Salesman B)", "salesman"),
    ("admin", "Admin@123", "Lakshmi (Admin Desk)", "admin"),
    ("production", "Prod@123", "Senthil (Production Lead)", "production"),
    ("auditor", "Audit@123", "CA Ramesh (Auditor)", "auditor"),
    ("owner", "Owner@123", "Murugan (Owner)", "owner"),
]


def seed_roles_and_users(db: Session) -> None:
    role_map: dict[str, Role] = {}
    for role_name, description in ROLES_SEED:
        role = db.scalar(select(Role).where(Role.name == role_name))
        if not role:
            role = Role(name=role_name, description=description)
            db.add(role)
            db.flush()
        role_map[role_name] = role

    for username, plain_password, full_name, role_name in USERS_SEED:
        existing = db.scalar(select(User).where(User.username == username))
        if not existing:
            db.add(
                User(
                    username=username,
                    password_hash=hash_password(plain_password),
                    full_name=full_name,
                    role_id=role_map[role_name].id,
                    is_active=True,
                )
            )
    db.commit()


def run_seed() -> None:
    with SessionLocal() as db:
        seed_roles_and_users(db)


if __name__ == "__main__":
    run_seed()
    print("Seed completed: roles and test users verified.")
