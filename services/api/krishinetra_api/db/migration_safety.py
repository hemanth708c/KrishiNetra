"""Optional fail-closed checks for a specifically targeted Alembic migration."""

from collections.abc import Callable, Mapping
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from krishinetra_api.core.config import MIGRATION_ROLE

EXPECTED_DATABASE_ENV = "KRISHINETRA_EXPECTED_DB_NAME"
APPROVED_MIGRATION_DATABASE = "krishinetra_test"
AUTH_MIGRATION_DATABASE = "krishinetra_auth_test"
APPROVED_MIGRATION_DATABASES = frozenset({APPROVED_MIGRATION_DATABASE, AUTH_MIGRATION_DATABASE})
POSTGIS_VERSION = "3.6.2"

_SAFETY_QUERY = text("""
    SELECT current_database() AS database_name,
           current_user AS role_name,
           current_setting('transaction_read_only') AS transaction_read_only,
           EXISTS (
               SELECT 1 FROM pg_extension WHERE extname = 'postgis'
           ) AS postgis_installed,
           (
               SELECT extversion FROM pg_extension WHERE extname = 'postgis'
           ) AS postgis_version,
           to_regtype('public.geography') IS NOT NULL AS public_geography_exists,
           to_regtype('geography') IS NOT NULL AS unqualified_geography_exists,
           to_regtype('geography') = to_regtype('public.geography')
               AS unqualified_geography_matches,
           CASE
               WHEN to_regtype('public.geography') IS NULL THEN false
               ELSE has_type_privilege(
                   current_user, to_regtype('public.geography')::oid, 'USAGE'
               )
           END AS geography_usage
""")


class MigrationSafetyError(RuntimeError):
    """Safe, value-free error raised when the optional migration guard fails."""


def validate_expected_database_setting(expected_database: str | None) -> bool:
    """Return whether the guard is enabled for an explicitly approved test DB."""
    if expected_database is None:
        return False
    if expected_database not in APPROVED_MIGRATION_DATABASES:
        raise MigrationSafetyError(
            "Expected-database guard accepts only explicitly approved test databases."
        )
    return True


def validate_migration_safety_state(state: Mapping[str, Any], expected_database: str) -> None:
    """Reject a mismatched target or missing/incompatible PostGIS prerequisites."""
    validate_expected_database_setting(expected_database)
    if state.get("database_name") != expected_database:
        raise MigrationSafetyError("Connected database does not match the expected database.")
    if state.get("role_name") != MIGRATION_ROLE:
        raise MigrationSafetyError("Migration safety check requires krishinetra_migrator.")
    if state.get("transaction_read_only") != "off":
        raise MigrationSafetyError("Migration connection is not writable.")
    if state.get("postgis_installed") is not True:
        raise MigrationSafetyError("Required PostGIS extension is not installed.")
    if state.get("postgis_version") != POSTGIS_VERSION:
        raise MigrationSafetyError("PostGIS extension version does not match the required version.")
    if state.get("public_geography_exists") is not True:
        raise MigrationSafetyError("Required public.geography type is unavailable.")
    if state.get("unqualified_geography_exists") is not True:
        raise MigrationSafetyError("Unqualified geography type is unavailable.")
    if state.get("unqualified_geography_matches") is not True:
        raise MigrationSafetyError("Unqualified geography does not resolve to public.geography.")
    if state.get("geography_usage") is not True:
        raise MigrationSafetyError("Migration role lacks USAGE on public.geography.")


def verify_expected_migration_target(connection: Connection, expected_database: str) -> None:
    """Run read-only prerequisite checks before Alembic configures/runs revisions."""
    validate_expected_database_setting(expected_database)
    try:
        with connection.begin():
            state = connection.execute(_SAFETY_QUERY).mappings().one()
    except Exception:
        raise MigrationSafetyError("Migration safety checks could not be completed.") from None
    validate_migration_safety_state(state, expected_database)


def run_guarded_migration(
    connection: Connection,
    expected_database: str | None,
    configure: Callable[[], None],
    execute_migrations: Callable[[], None],
) -> None:
    """Validate the target first, then configure Alembic and execute revisions."""
    guard_enabled = validate_expected_database_setting(expected_database)
    if guard_enabled:
        verify_expected_migration_target(connection, expected_database)
    configure()
    execute_migrations()
