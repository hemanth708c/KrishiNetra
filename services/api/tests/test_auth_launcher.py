import pytest

from krishinetra_api import __main__ as launcher
from krishinetra_api.core.config import (
    AuthConfigurationError,
    RateLimitConfigurationError,
    RuntimeSecurityConfigurationError,
)


@pytest.mark.parametrize("secret", [None, "invalid-short-secret"])
def test_invalid_token_configuration_fails_before_prompt_or_engine(
    monkeypatch: pytest.MonkeyPatch, secret: str | None
) -> None:
    env_name = "KRISHINETRA_AUTH_SIGNING_SECRET"
    monkeypatch.delenv(env_name, raising=False)
    if secret is not None:
        monkeypatch.setenv(env_name, secret)

    prompt_calls: list[str] = []
    engine_calls: list[object] = []
    monkeypatch.setattr(launcher, "secure_getpass", lambda prompt: prompt_calls.append(prompt))
    monkeypatch.setattr(
        launcher, "create_engine", lambda *args, **kwargs: engine_calls.append(args)
    )

    with pytest.raises(AuthConfigurationError, match="missing or invalid"):
        launcher.run()

    assert prompt_calls == []
    assert engine_calls == []


@pytest.mark.parametrize("runtime_mode", [None, "staging"])
def test_missing_or_invalid_runtime_mode_fails_before_prompt_or_engine(
    monkeypatch: pytest.MonkeyPatch, runtime_mode: str | None
) -> None:
    monkeypatch.setenv("KRISHINETRA_AUTH_SIGNING_SECRET", "a" * 40)
    monkeypatch.delenv("KRISHINETRA_RUNTIME_ENVIRONMENT", raising=False)
    if runtime_mode is not None:
        monkeypatch.setenv("KRISHINETRA_RUNTIME_ENVIRONMENT", runtime_mode)

    prompt_calls: list[str] = []
    engine_calls: list[object] = []
    monkeypatch.setattr(launcher, "secure_getpass", lambda prompt: prompt_calls.append(prompt))
    monkeypatch.setattr(
        launcher, "create_engine", lambda *args, **kwargs: engine_calls.append(args)
    )

    with pytest.raises(RuntimeSecurityConfigurationError, match="missing or invalid"):
        launcher.run()

    assert prompt_calls == []
    assert engine_calls == []


def test_explicit_development_mode_preserves_local_launcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KRISHINETRA_AUTH_SIGNING_SECRET", "a" * 40)
    monkeypatch.setenv("KRISHINETRA_RUNTIME_ENVIRONMENT", "development")
    prompt_calls: list[str] = []
    engine_calls: list[object] = []
    uvicorn_calls: list[tuple[object, dict[str, object]]] = []

    class FakeEngine:
        def dispose(self) -> None:
            return None

    fake_engine = FakeEngine()
    monkeypatch.setattr(
        launcher, "secure_getpass", lambda prompt: prompt_calls.append(prompt) or "unused"
    )
    monkeypatch.setattr(
        launcher,
        "create_engine",
        lambda *args, **kwargs: engine_calls.append(args) or fake_engine,
    )
    monkeypatch.setattr(launcher, "sessionmaker", lambda **kwargs: object())
    monkeypatch.setattr(launcher, "create_app", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        launcher.uvicorn,
        "run",
        lambda application, **kwargs: uvicorn_calls.append((application, kwargs)),
    )

    launcher.run()

    assert len(prompt_calls) == 1
    assert len(engine_calls) == 1
    assert len(uvicorn_calls) == 1


def test_production_without_trusted_ingress_fails_before_prompt_or_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KRISHINETRA_AUTH_SIGNING_SECRET", "a" * 40)
    monkeypatch.setenv("KRISHINETRA_RUNTIME_ENVIRONMENT", "production")
    monkeypatch.delenv("KRISHINETRA_RUNTIME_TRUSTED_INGRESS_RATE_LIMITING", raising=False)
    prompt_calls: list[str] = []
    engine_calls: list[object] = []
    monkeypatch.setattr(launcher, "secure_getpass", lambda prompt: prompt_calls.append(prompt))
    monkeypatch.setattr(
        launcher, "create_engine", lambda *args, **kwargs: engine_calls.append(args)
    )

    with pytest.raises(RateLimitConfigurationError, match="trusted ingress"):
        launcher.run()

    assert prompt_calls == []
    assert engine_calls == []
