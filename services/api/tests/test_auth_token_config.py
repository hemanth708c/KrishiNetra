import pytest
from pydantic import SecretStr

from krishinetra_api.core.config import AuthConfigurationError, AuthTokenSettings

SECRET_ENV = "KRISHINETRA_AUTH_SIGNING_SECRET"


def test_signing_secret_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SECRET_ENV, raising=False)

    with pytest.raises(AuthConfigurationError, match="missing or invalid"):
        AuthTokenSettings(_env_file=None)


@pytest.mark.parametrize("secret", ["short", " " * 40])
def test_signing_secret_rejects_short_or_blank_values(
    monkeypatch: pytest.MonkeyPatch, secret: str
) -> None:
    monkeypatch.setenv(SECRET_ENV, secret)

    with pytest.raises(AuthConfigurationError) as error:
        AuthTokenSettings(_env_file=None)

    assert not secret.strip() or secret.strip() not in str(error.value)


def test_valid_signing_secret_is_redacted_from_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "s" * 48
    monkeypatch.setenv(SECRET_ENV, secret)

    settings = AuthTokenSettings(_env_file=None)

    assert isinstance(settings.signing_secret, SecretStr)
    assert secret not in repr(settings)
    assert settings.issuer == "krishinetra-api"
    assert settings.audience == "krishinetra-client"
