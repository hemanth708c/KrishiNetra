"""Registration, password login, and current-user endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import get_current_user
from krishinetra_api.api.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    LoginResponse,
    RegistrationRequest,
    RegistrationResponse,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.models.user import User
from krishinetra_api.security.phone_numbers import PhoneNumberError, normalize_phone_number
from krishinetra_api.security.rate_limit import RateLimiter
from krishinetra_api.services.auth import (
    InvalidCredentials,
    InvalidRegistrationInput,
    RegistrationConflict,
    authenticate_user,
    register_user,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

_REGISTER_IP_LIMIT = (5, 3600.0)
_REGISTER_PHONE_LIMIT = (3, 3600.0)
_LOGIN_IP_LIMIT = (20, 60.0)
_LOGIN_PHONE_LIMIT = (10, 60.0)


def _request_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _consume(limiter: RateLimiter, key: str, policy: tuple[int, float]) -> None:
    decision = limiter.consume(key, limit=policy[0], window_seconds=policy[1])
    if not decision.allowed:
        retry_after = decision.retry_after_seconds or 60
        raise HTTPException(
            status_code=429,
            detail="Too many requests.",
            headers={"Retry-After": str(retry_after)},
        )


def _limiter(request: Request) -> RateLimiter:
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        raise HTTPException(status_code=503, detail="Authentication unavailable.")
    return limiter


def _token_settings(request: Request):
    settings = getattr(request.app.state, "auth_token_settings", None)
    if settings is None:
        raise HTTPException(status_code=503, detail="Authentication unavailable.")
    return settings


@router.post(
    "/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def register(
    payload: RegistrationRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> RegistrationResponse:
    limiter = _limiter(request)
    ip = _request_ip(request)
    _consume(limiter, f"register:ip:{ip}", _REGISTER_IP_LIMIT)

    try:
        normalized_phone = normalize_phone_number(payload.phone_number)
    except PhoneNumberError:
        raise HTTPException(status_code=422, detail="Invalid registration details.") from None
    _consume(limiter, f"register:phone:{normalized_phone}", _REGISTER_PHONE_LIMIT)

    try:
        register_user(
            session,
            display_name=payload.display_name,
            phone_number=normalized_phone,
            password=payload.password.get_secret_value(),
            preferred_language=payload.preferred_language,
        )
    except (RegistrationConflict, IntegrityError):
        # Do not reveal whether this phone number is already registered.
        return RegistrationResponse()
    except InvalidRegistrationInput:
        raise HTTPException(status_code=422, detail="Invalid registration details.") from None

    return RegistrationResponse()


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    limiter = _limiter(request)
    ip = _request_ip(request)
    _consume(limiter, f"login:ip:{ip}", _LOGIN_IP_LIMIT)
    try:
        identifier = normalize_phone_number(payload.phone_number)
    except PhoneNumberError:
        identifier = payload.phone_number
    _consume(limiter, f"login:phone:{identifier}", _LOGIN_PHONE_LIMIT)

    try:
        token = authenticate_user(
            session,
            phone_number=payload.phone_number,
            password=payload.password.get_secret_value(),
            token_settings=_token_settings(request),
        )
    except InvalidCredentials:
        raise HTTPException(
            status_code=401,
            detail="Invalid phone number or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return LoginResponse(access_token=token)


@router.get("/me", response_model=CurrentUserResponse)
def current_user(user: Annotated[User, Depends(get_current_user)]) -> CurrentUserResponse:
    roles = sorted(
        {assignment.role for assignment in user.role_assignments if assignment.revoked_at is None}
    )
    return CurrentUserResponse(
        user_id=user.id,
        display_name=user.display_name,
        phone_number=user.phone_number,
        phone_verified=user.phone_verified_at is not None,
        preferred_language=user.preferred_language,  # type: ignore[arg-type]
        roles=roles,  # type: ignore[arg-type]
    )
