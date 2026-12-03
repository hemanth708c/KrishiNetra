import warnings
from types import SimpleNamespace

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
    monkeypatch.setattr(prompts, "_platform_name", lambda: "posix")

    with pytest.raises(prompts.GetPassWarning):
        prompts.secure_getpass("Password: ")

    assert not fallback_completed


def test_windows_uses_secure_console_reader_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fallback_calls: list[str] = []

    def secure_fallback(prompt: str) -> str:
        fallback_calls.append(prompt)
        return "secret"

    monkeypatch.setattr(
        prompts,
        "getpass",
        lambda _: pytest.fail("Windows must read directly from the no-echo console."),
    )
    monkeypatch.setattr(prompts, "_platform_name", lambda: "nt")
    monkeypatch.setattr(prompts, "_windows_console_getpass", secure_fallback)

    assert prompts.secure_getpass("Password: ") == "secret"
    assert fallback_calls == ["Password: "]


def test_windows_console_reader_does_not_echo_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    input_characters = iter(["s", "e", "c", "r", "e", "t", "\r"])
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(input_characters))
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    assert prompts._windows_console_getpass("Password: ") == "secret"
    assert capsys.readouterr().err == "Password: \n"


def test_windows_console_reader_handles_backspace_without_echo(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    input_characters = iter(["s", "e", "x", "\b", "c", "r", "e", "t", "\r"])
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(input_characters))
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    assert prompts._windows_console_getpass("Password: ") == "secret"
    assert capsys.readouterr().err == "Password: \n"


def test_windows_console_reader_ignores_extended_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    input_characters = iter(["a", "\xe0", "H", "b", "\n"])
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(input_characters))
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    assert prompts._windows_console_getpass("Password: ") == "ab"
    assert capsys.readouterr().err == "Password: \n"


def test_windows_console_reader_discards_stale_enter_before_prompt(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pending_keys = ["\r"]
    typed_keys = iter(["t", "e", "s", "t", "\r"])

    def getwch() -> str:
        if pending_keys:
            return pending_keys.pop(0)
        return next(typed_keys)

    fake_msvcrt = SimpleNamespace(kbhit=lambda: bool(pending_keys), getwch=getwch)
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    assert prompts._windows_console_getpass("Password: ") == "test"
    assert capsys.readouterr().err == "Password: \n"


def test_secure_getpass_rejects_empty_windows_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prompts, "_platform_name", lambda: "nt")
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: "\r")
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    with pytest.raises(ValueError, match="no input"):
        prompts.secure_getpass("Password: ")


def test_windows_console_reader_handles_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: "\x03")
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    with pytest.raises(KeyboardInterrupt):
        prompts._windows_console_getpass("Password: ")


@pytest.mark.parametrize("eof_character", ["\x04", "\x1a", ""])
def test_windows_console_reader_handles_eof(
    monkeypatch: pytest.MonkeyPatch, eof_character: str
) -> None:
    fake_msvcrt = SimpleNamespace(kbhit=lambda: False, getwch=lambda: eof_character)
    monkeypatch.setitem(__import__("sys").modules, "msvcrt", fake_msvcrt)

    with pytest.raises(EOFError):
        prompts._windows_console_getpass("Password: ")
