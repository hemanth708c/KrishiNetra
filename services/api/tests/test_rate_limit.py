import pytest

from krishinetra_api.core.config import RateLimitConfigurationError, RuntimeSecuritySettings
from krishinetra_api.main import create_app
from krishinetra_api.security.rate_limit import (
    InMemoryRateLimiter,
    RateLimitDecision,
    RateLimiter,
    TrustedIngressRateLimiter,
    validate_rate_limiter_configuration,
)


def test_in_memory_limiter_implements_interface_and_enforces_window() -> None:
    now = [100.0]
    limiter = InMemoryRateLimiter(clock=lambda: now[0])
    assert isinstance(limiter, RateLimiter)

    assert limiter.consume("opaque-key", limit=2, window_seconds=10).allowed
    assert limiter.consume("opaque-key", limit=2, window_seconds=10).allowed
    denied = limiter.consume("opaque-key", limit=2, window_seconds=10)

    assert not denied.allowed
    assert denied.retry_after_seconds == 10
    now[0] += 10
    assert limiter.consume("opaque-key", limit=2, window_seconds=10).allowed


def test_limiter_validates_parameters_without_logging_keys(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sensitive_key = "+919876543210"
    limiter = InMemoryRateLimiter()

    with pytest.raises(ValueError), caplog.at_level("DEBUG"):
        limiter.consume(sensitive_key, limit=0, window_seconds=60)

    assert sensitive_key not in caplog.text
    assert not any(sensitive_key.encode() in digest for digest in limiter._events)


def test_limiter_fails_closed_when_local_capacity_is_full() -> None:
    now = [10.0]
    limiter = InMemoryRateLimiter(max_keys=1, clock=lambda: now[0])

    assert limiter.consume("first", limit=2, window_seconds=5).allowed
    blocked = limiter.consume("second", limit=2, window_seconds=5)
    assert not blocked.allowed
    assert blocked.retry_after_seconds == 5


def test_development_accepts_in_memory_limiter() -> None:
    validate_rate_limiter_configuration(
        RuntimeSecuritySettings(environment="development"), InMemoryRateLimiter()
    )


def test_app_factory_requires_explicit_mode_for_in_memory_limiter() -> None:
    with pytest.raises(RateLimitConfigurationError, match="explicit runtime environment"):
        create_app(lambda: None, rate_limiter=InMemoryRateLimiter())


def test_production_rejects_in_memory_limiter_without_trusted_ingress() -> None:
    settings = RuntimeSecuritySettings(environment="production")

    with pytest.raises(RateLimitConfigurationError, match="trusted ingress"):
        validate_rate_limiter_configuration(settings, InMemoryRateLimiter())


def test_production_accepts_explicit_trusted_ingress_with_local_limiter() -> None:
    settings = RuntimeSecuritySettings(environment="production", trusted_ingress_rate_limiting=True)

    validate_rate_limiter_configuration(settings, InMemoryRateLimiter())


def test_production_accepts_injected_shared_limiter() -> None:
    class SharedLimiter:
        def consume(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision:
            return RateLimitDecision(True)

    validate_rate_limiter_configuration(
        RuntimeSecuritySettings(environment="production"), SharedLimiter()
    )


def test_production_accepts_explicit_trusted_ingress_without_local_limiter() -> None:
    settings = RuntimeSecuritySettings(environment="production", trusted_ingress_rate_limiting=True)

    validate_rate_limiter_configuration(settings, None)
    application = create_app(lambda: None, runtime_security_settings=settings)
    assert isinstance(application.state.rate_limiter, TrustedIngressRateLimiter)
