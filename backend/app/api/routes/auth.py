"""
Authentication and user listing routes.

Why this is designed this way:
Issues JWTs exclusively inside `httpOnly` cookies on login so browser JS cannot
exfiltrate tokens via XSS, while enforcing role permissions server-side via
`require_roles` on protected routes.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.deps import get_current_user, get_db, require_roles
from app.core.security import create_access_token, verify_password
from app.models.auth import User
from app.schemas.auth import LoginRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> User:
    stmt = select(User).options(joinedload(User.role)).where(User.username == payload.username.strip())
    user = db.scalar(stmt)
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    settings = get_settings()
    token = create_access_token(user_id=user.id, username=user.username, role=user.role.name)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
        path="/",
    )
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "owner")),
) -> list[User]:
    stmt = select(User).options(joinedload(User.role)).order_by(User.id)
    return list(db.scalars(stmt).all())
