"""Unit tests for production CORS configuration and ASGI URL normalization."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from krishinetra_api.asgi import _resolve_runtime_database_url, normalize_database_url
from krishinetra_api.core.config import (
    RuntimeSecurityConfigurationError,
    RuntimeSecuritySettings,
)
from krishinetra_api.main import create_app


def test_runtime_security_parses_comma_separated_cors_origins() -> None:
    settings = RuntimeSecuritySettings(
        environment="production",
        trusted_ingress_rate_limiting=True,
        cors_allowed_origins="https://krishinetra.vercel.app/, https://app.example.com",
    )
    assert settings.cors_allowed_origins == (
        "https://krishinetra.vercel.app",
        "https://app.example.com",
    )


def test_create_app_attaches_explicit_cors_headers() -> None:
    settings = RuntimeSecuritySettings(
        environment="production",
        trusted_ingress_rate_limiting=True,
        cors_allowed_origins=("https://krishinetra.vercel.app",),
    )
    app = create_app(lambda: None, runtime_security_settings=settings)
    client = TestClient(app)

    allowed = client.options(
        "/health/live",
        headers={
            "Origin": "https://krishinetra.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://krishinetra.vercel.app"

    blocked = client.options(
        "/health/live",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_normalize_database_url_converts_postgres_scheme() -> None:
    url = normalize_database_url("postgres://user:pass@db.example.com:5432/prod_db?sslmode=require")
    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.example.com"
    assert url.database == "prod_db"
    assert url.query["sslmode"] == "require"


def test_resolve_runtime_database_url_fails_safely_without_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("KRISHINETRA_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("KRISHINETRA_DB_PASSWORD", raising=False)
    with pytest.raises(RuntimeSecurityConfigurationError, match="Database configuration missing"):
        _resolve_runtime_database_url()
