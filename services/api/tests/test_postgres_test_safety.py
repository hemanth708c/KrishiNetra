import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from krishinetra_api.db.postgres_test_safety import (
    APPROVED_TEST_DATABASE,
    AUTH_TEST_DATABASE,
    prompted_migration_url,
    validate_postgres_test_target,
)
from krishinetra_api.security import prompts


@pytest.mark.parametrize("database", [APPROVED_TEST_DATABASE, AUTH_TEST_DATABASE])
@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1"])
def test_accepts_approved_test_databases_and_local_hosts(database: str, host: str) -> None:
    assert validate_postgres_test_target(database, host) == host


@pytest.mark.parametrize("host", [None, "", "   ", "db.example.com", "192.168.1.20"])
def test_rejects_missing_or_unapproved_hosts(host: str | None) -> None:
    with pytest.raises(ValueError, match="local host"):
        validate_postgres_test_target(APPROVED_TEST_DATABASE, host)


def test_rejects_wrong_database_even_with_local_host() -> None:
    with pytest.raises(ValueError, match="approved test database"):
        validate_postgres_test_target("krishinetra_dev", "127.0.0.1")


def test_rejects_arbitrary_database_name() -> None:
    with pytest.raises(ValueError, match="approved test database"):
        validate_postgres_test_target("krishinetra_auth_test_copy", "127.0.0.1")


def test_accepts_localhost_case_insensitively_and_normalizes_it() -> None:
    assert validate_postgres_test_target(APPROVED_TEST_DATABASE, "LOCALHOST") == "localhost"


@pytest.mark.parametrize("enter", ["\r", "\n"])
def test_nonempty_windows_password_reaches_mock_url_builder_without_echo(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    enter: str,
) -> None:
    characters = iter([*"test-only-password", enter])
    monkeypatch.setattr(prompts, "_platform_name", lambda: "nt")
    monkeypatch.setitem(
        sys.modules,
        "msvcrt",
        SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(characters)),
    )
    settings = object()
    expected_url = object()
    url_builder = Mock(return_value=expected_url)

    result = prompted_migration_url(settings, prompts.secure_getpass, url_builder)

    assert result is expected_url
    url_builder.assert_called_once_with(settings, "test-only-password")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.endswith("\n")
    assert "test-only-password" not in captured.err
    assert "test-only-password" not in caplog.text


def test_enter_without_password_refuses_url_building(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    characters = iter(["\r"])
    monkeypatch.setattr(prompts, "_platform_name", lambda: "nt")
    monkeypatch.setitem(
        sys.modules,
        "msvcrt",
        SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(characters)),
    )
    url_builder = Mock()

    with pytest.raises(ValueError, match="no input"):
        prompted_migration_url(object(), prompts.secure_getpass, url_builder)

    url_builder.assert_not_called()


@pytest.mark.parametrize("eof_character", ["\x04", "\x1a"])
def test_windows_eof_refuses_url_building(
    monkeypatch: pytest.MonkeyPatch, eof_character: str
) -> None:
    characters = iter([eof_character])
    monkeypatch.setattr(prompts, "_platform_name", lambda: "nt")
    monkeypatch.setitem(
        sys.modules,
        "msvcrt",
        SimpleNamespace(kbhit=lambda: False, getwch=lambda: next(characters)),
    )
    url_builder = Mock()

    with pytest.raises(EOFError):
        prompted_migration_url(object(), prompts.secure_getpass, url_builder)

    url_builder.assert_not_called()
