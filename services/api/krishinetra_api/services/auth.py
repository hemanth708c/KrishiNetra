"""Authentication and registration business logic."""

import secrets
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.core.config import AuthTokenSettings
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.passwords import hash_password, verify_password
from krishinetra_api.security.phone_numbers import PhoneNumberError, normalize_phone_number
from krishinetra_api.security.tokens import create_access_token


class InvalidCredentials(Exception):
    """Raised with no distinction between unknown user and invalid credentials."""


class RegistrationConflict(Exception):
    """Raised when registration conflicts with an existing unique value."""


class InvalidRegistrationInput(Exception):
    """Raised for safe registration validation failures."""


@dataclass(frozen=True)
class RegisteredUser:
    user_id: UUID
    display_name: str
    phone_number: str
    preferred_language: str


def _make_dummy_password_hash() -> str:
    dummy_password = secrets.token_urlsafe(32)
    try:
        return hash_password(dummy_password)
    finally:
        del dummy_password


_DUMMY_PASSWORD_HASH = _make_dummy_password_hash()


def register_user(
    session: Session,
    *,
    display_name: str,
    phone_number: str,
    password: str,
    preferred_language: str,
) -> RegisteredUser:
    normalized_name = display_name.strip()
    if not normalized_name:
        raise InvalidRegistrationInput("Display name is required.")
    try:
        normalized_phone = normalize_phone_number(phone_number)
    except PhoneNumberError:
        raise InvalidRegistrationInput("Enter a valid phone number.") from None

    user = User(
        id=uuid4(),
        display_name=normalized_name,
        phone_number=normalized_phone,
        password_hash=hash_password(password),
        phone_verified_at=None,
        preferred_language=preferred_language,
        is_active=True,
    )
    try:
        with session.begin():
            session.add(user)
            session.flush()
            session.add(RoleAssignment(user_id=user.id, role="farmer"))
            session.flush()
    except IntegrityError:
        raise RegistrationConflict("Registration could not be completed.") from None

    return RegisteredUser(
        user_id=user.id,
        display_name=normalized_name,
        phone_number=normalized_phone,
        preferred_language=preferred_language,
    )


def authenticate_user(
    session: Session,
    *,
    phone_number: str,
    password: str,
    token_settings: AuthTokenSettings,
) -> str:
    password_to_verify = password if password else "\0"
    try:
        normalized_phone = normalize_phone_number(phone_number)
    except PhoneNumberError:
        verify_password(password_to_verify, _DUMMY_PASSWORD_HASH)
        raise InvalidCredentials from None

    user = session.scalar(select(User).where(User.phone_number == normalized_phone))
    stored_hash = (
        user.password_hash
        if user is not None and user.is_active and user.password_hash is not None
        else _DUMMY_PASSWORD_HASH
    )
    password_matches = verify_password(password_to_verify, stored_hash)
    if user is None or not user.is_active or user.password_hash is None or not password_matches:
        raise InvalidCredentials from None

    # Phone verification is deliberately not required for password login.
    return create_access_token(user.id, token_settings)
