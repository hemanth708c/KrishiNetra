from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from pydantic import SecretStr

from krishinetra_api.core.config import AuthTokenSettings
from krishinetra_api.security.tokens import (
    ACCESS_TOKEN_TTL,
    ALGORITHM,
    InvalidAccessToken,
    create_access_token,
    decode_access_token,
)

TEST_SIGNING_SECRET = "test-only-secret-long-enough-for-hmac-sha256-and-hmac-sha384"


@pytest.fixture
def settings() -> AuthTokenSettings:
    return AuthTokenSettings(
        signing_secret=SecretStr(TEST_SIGNING_SECRET),
        _env_file=None,
    )


def test_access_token_is_signed_for_fifteen_minutes_and_contains_no_personal_data(
    settings: AuthTokenSettings,
) -> None:
    subject = uuid4()
    token = create_access_token(subject, settings)
    claims = jwt.decode(
        token,
        settings.signing_secret.get_secret_value(),
        algorithms=[ALGORITHM],
        issuer=settings.issuer,
        audience=settings.audience,
    )

    assert decode_access_token(token, settings) == subject
    assert claims["exp"] - claims["iat"] == int(ACCESS_TOKEN_TTL.total_seconds()) == 900
    assert set(claims) == {"sub", "iss", "aud", "iat", "exp"}


def test_rejects_wrong_signature(settings: AuthTokenSettings) -> None:
    other = AuthTokenSettings(
        signing_secret=SecretStr("different-test-only-secret-long-enough-for-hmac-sha256"),
        _env_file=None,
    )
    token = create_access_token(uuid4(), other)

    with pytest.raises(InvalidAccessToken, match="Invalid access token"):
        decode_access_token(token, settings)


@pytest.mark.parametrize(
    ("algorithm", "issuer", "audience"),
    [
        ("HS384", "krishinetra-api", "krishinetra-client"),
        ("HS256", "wrong-issuer", "krishinetra-client"),
        ("HS256", "krishinetra-api", "wrong-audience"),
    ],
)
def test_rejects_wrong_algorithm_issuer_or_audience(
    settings: AuthTokenSettings, algorithm: str, issuer: str, audience: str
) -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": issuer,
            "aud": audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=1)).timestamp()),
        },
        settings.signing_secret.get_secret_value(),
        algorithm=algorithm,
    )

    with pytest.raises(InvalidAccessToken):
        decode_access_token(token, settings)


def test_rejects_expired_token(settings: AuthTokenSettings) -> None:
    token = create_access_token(
        uuid4(), settings, issued_at=datetime.now(UTC) - timedelta(minutes=16)
    )

    with pytest.raises(InvalidAccessToken):
        decode_access_token(token, settings)


def test_rejects_naive_issue_time(settings: AuthTokenSettings) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        create_access_token(uuid4(), settings, issued_at=datetime(2026, 1, 1))


def test_safe_token_error_does_not_echo_token_or_log(caplog: pytest.LogCaptureFixture) -> None:
    settings = AuthTokenSettings(
        signing_secret=SecretStr(TEST_SIGNING_SECRET),
        _env_file=None,
    )
    sensitive_token = "sensitive-token-marker"

    with pytest.raises(InvalidAccessToken) as error:
        decode_access_token(sensitive_token, settings)

    assert sensitive_token not in str(error.value)
    assert caplog.text == ""
