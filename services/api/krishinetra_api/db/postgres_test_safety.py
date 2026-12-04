"""Target validation for opt-in PostgreSQL integration tests."""

from collections.abc import Callable

APPROVED_TEST_DATABASE = "krishinetra_test"
AUTH_TEST_DATABASE = "krishinetra_auth_test"
APPROVED_TEST_DATABASES = frozenset({APPROVED_TEST_DATABASE, AUTH_TEST_DATABASE})
APPROVED_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def validate_postgres_test_target(database_name: str, host: str | None) -> str:
    """Return the normalized local host or reject an unsafe/missing test target."""
    if database_name not in APPROVED_TEST_DATABASES:
        raise ValueError(
            "PostgreSQL integration tests require an explicitly approved test database."
        )
    if host is None or not host.strip():
        raise ValueError("Set KRISHINETRA_DB_HOST explicitly to an approved local host.")

    normalized_host = host.strip().casefold()
    if normalized_host not in APPROVED_LOCAL_HOSTS:
        raise ValueError("PostgreSQL integration tests require an approved local host.")
    return normalized_host


def prompted_migration_url[SettingsT, UrlT](
    settings: SettingsT,
    password_prompt: Callable[[str], str],
    url_builder: Callable[[SettingsT, str], UrlT],
) -> UrlT:
    """Build a migrator URL from a non-empty, securely prompted password."""
    database_name = getattr(settings, "name", APPROVED_TEST_DATABASE)
    password = password_prompt(f"Password for krishinetra_migrator on {database_name}: ")
    if not password:
        raise ValueError("Password prompt returned no input; refusing database connection.")
    url = url_builder(settings, password)
    del password
    return url
