import warnings

import pytest

from krishinetra_api.security import prompts


def test_secure_getpass_rejects_echo_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    fallback_completed = False

    def insecure_getpass(_: str) -> str:
        nonlocal fallback_completed
        warnings.warn("echo-free input unavailable", prompts.GetPassWarning, stacklevel=2)
        fallback_completed = True
        return "would-be-visible-input"

    monkeypatch.setattr(prompts, "getpass", insecure_getpass)

    with pytest.raises(prompts.GetPassWarning):
        prompts.secure_getpass("Password: ")

    assert not fallback_completed
