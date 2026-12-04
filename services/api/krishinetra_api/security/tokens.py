"""Short-lived signed access-token creation and validation."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from jwt import InvalidTokenError

from krishinetra_api.core.config import AuthTokenSettings

ALGORITHM = "HS256"
ACCESS_TOKEN_TTL = timedelta(minutes=15)
_REQUIRED_CLAIMS = ["sub", "iss", "aud", "iat", "exp"]


class InvalidAccessToken(ValueError):
    """Raised for any malformed, expired, or untrusted access token."""


def create_access_token(
    subject: UUID,
    settings: AuthTokenSettings,
    *,
    issued_at: datetime | None = None,
) -> str:
    """Sign a minimal 15-minute token; role and personal data are not embedded."""
    now = issued_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Token issue time must be timezone-aware.")
    issued_timestamp = int(now.timestamp())
    payload = {
        "sub": str(subject),
        "iss": settings.issuer,
        "aud": settings.audience,
        "iat": issued_timestamp,
        "exp": int((now + ACCESS_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(
        payload,
        settings.signing_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str, settings: AuthTokenSettings) -> UUID:
    """Validate fixed algorithm, signature, issuer, audience, and expiry."""
    try:
        claims = jwt.decode(
            token,
            settings.signing_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            issuer=settings.issuer,
            audience=settings.audience,
            options={"require": _REQUIRED_CLAIMS},
        )
        return UUID(claims["sub"])
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise InvalidAccessToken("Invalid access token.") from None
