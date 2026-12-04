"""Authentication dependencies for protected API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from krishinetra_api.db.session import get_db
from krishinetra_api.models.user import User
from krishinetra_api.security.tokens import InvalidAccessToken, decode_access_token

_bearer = HTTPBearer(auto_error=False)


def active_roles(user: User) -> set[str]:
    """Return active (non-revoked) role names assigned to a user."""
    return {
        assignment.role for assignment in user.role_assignments if assignment.revoked_at is None
    }


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = getattr(request.app.state, "auth_token_settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="Authentication unavailable.")
    try:
        user_id: UUID = decode_access_token(credentials.credentials, settings)
    except InvalidAccessToken:
        raise HTTPException(
            status_code=401,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    user = session.scalar(
        select(User).options(selectinload(User.role_assignments)).where(User.id == user_id)
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_farmer(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Require an authenticated user with an active farmer role assignment."""
    if "farmer" not in active_roles(user):
        raise HTTPException(status_code=403, detail="Farmer role required.")
    return user
