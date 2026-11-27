"""
Authentication and server-side RBAC dependencies.

Why this is designed this way:
Role enforcement lives in FastAPI dependencies (`require_roles`) rather than UI route
guards alone. Even if a client calls an API directly, `auditor` is blocked from writes
and `salesman` is restricted from admin/production operations at the server boundary.
"""

from collections.abc import Callable, Generator

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import decode_access_token
from app.models.auth import User


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _extract_token(
    cookie_token: str | None,
    authorization: str | None,
) -> str | None:
    if cookie_token:
        return cookie_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def get_current_user(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    batchledger_access_token: str | None = Cookie(default=None, alias=get_settings().COOKIE_NAME),
) -> User:
    token = _extract_token(batchledger_access_token, authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )

    stmt = select(User).options(joinedload(User.role)).where(User.id == user_id)
    user = db.scalar(stmt)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.name}' does not have permission for this action",
            )
        return current_user

    return _role_guard
