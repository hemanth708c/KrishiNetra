"""Opt-in authentication integration tests for the migrated local test database.

These tests never create, drop, or alter schema objects. They insert uniquely
identified test users and remove only those users and their role assignments.
Run with KRISHINETRA_RUN_AUTH_POSTGRES_TESTS=1 and KRISHINETRA_DB_HOST=127.0.0.1.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, selectinload, sessionmaker

from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    RUNTIME_ROLE,
    AuthTokenSettings,
    DatabaseSettings,
    RuntimeSecuritySettings,
    migration_database_url,
    runtime_database_url,
)
from krishinetra_api.db.postgres_test_safety import (
    AUTH_TEST_DATABASE,
    prompted_migration_url,
    validate_postgres_test_target,
)
from krishinetra_api.main import create_app
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.passwords import verify_password
from krishinetra_api.security.phone_numbers import normalize_phone_number
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token, decode_access_token
from krishinetra_api.services import auth as auth_service
from krishinetra_api.services.auth import RegistrationConflict, register_user

EXPECTED_REVISION = "0003_authentication_foundation"
EXPECTED_TABLES = {
    "users",
    "role_assignments",
    "farmer_profiles",
    "crops",
    "crop_varieties",
    "reports",
    "predictions",
}
UNRELATED_TABLES = frozenset(
    {"farmer_profiles", "reports", "predictions", "crops", "crop_varieties"}
)
REQUIRED_TABLE_PRIVILEGES = {
    "users": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "role_assignments": ("SELECT", "INSERT", "DELETE"),
}
ALL_RELATION_PRIVILEGES = (
    "SELECT",
    "INSERT",
    "UPDATE",
    "DELETE",
    "TRUNCATE",
    "REFERENCES",
    "TRIGGER",
    "MAINTAIN",
    "COLUMN SELECT",
    "COLUMN INSERT",
    "COLUMN UPDATE",
    "COLUMN REFERENCES",
)
REQUIRED_USER_COLUMNS = {
    "id",
    "display_name",
    "phone_number",
    "password_hash",
    "phone_verified_at",
    "preferred_language",
    "is_active",
    "created_at",
    "updated_at",
}
REQUIRED_ROLE_ASSIGNMENT_COLUMNS = {
    "id",
    "user_id",
    "role",
    "assigned_by_user_id",
    "revoked_at",
    "created_at",
    "updated_at",
}
TOKEN_SETTINGS = AuthTokenSettings(
    signing_secret=secrets.token_urlsafe(48),
    _env_file=None,
)


def _test_password() -> str:
    """Return an ephemeral test credential without storing one in source."""
    return secrets.token_urlsafe(32)


def _is_exact_ipv4_loopback(address: str | None) -> bool:
    if address is None:
        return False
    try:
        normalized = ipaddress.ip_interface(address).ip
    except ValueError:
        return False
    return normalized == ipaddress.IPv4Address("127.0.0.1")


@pytest.fixture(scope="session")
def auth_migration_preflight() -> DatabaseSettings:
    """Validate the migrated test database with a read-only migrator connection."""
    if os.environ.get("KRISHINETRA_RUN_AUTH_POSTGRES_TESTS") != "1":
        pytest.skip("Set KRISHINETRA_RUN_AUTH_POSTGRES_TESTS=1 to opt into krishinetra_auth_test.")

    host = validate_postgres_test_target(AUTH_TEST_DATABASE, os.environ.get("KRISHINETRA_DB_HOST"))
    if host != "127.0.0.1":
        raise RuntimeError("Authentication integration tests require host 127.0.0.1.")
    settings = DatabaseSettings(host=host, port=5432, name=AUTH_TEST_DATABASE)
    migration_url = prompted_migration_url(settings, secure_getpass, migration_database_url)
    from sqlalchemy import create_engine

    migration_engine = create_engine(
        migration_url,
        connect_args={"connect_timeout": settings.connect_timeout},
        hide_parameters=True,
        pool_pre_ping=True,
    )
    try:
        with migration_engine.connect() as connection:
            with connection.begin():
                # This is the first statement in the transaction; all preflight SQL is read-only.
                connection.execute(text("SET TRANSACTION READ ONLY"))
                database, role, server_address, server_port, read_only = connection.execute(
                    text("""
                        SELECT current_database(), current_user, inet_server_addr()::text,
                               inet_server_port(), current_setting('transaction_read_only')
                    """)
                ).one()
                if (database, role, server_port, read_only) != (
                    AUTH_TEST_DATABASE,
                    MIGRATION_ROLE,
                    5432,
                    "on",
                ) or not _is_exact_ipv4_loopback(server_address):
                    raise RuntimeError(
                        "Migration preflight identity mismatch: "
                        f"actual database={database!r}, role={role!r}, "
                        f"server_address={server_address!r}, server_port={server_port!r}, "
                        f"transaction_read_only={read_only!r}; "
                        f"expected database={AUTH_TEST_DATABASE!r}, role={MIGRATION_ROLE!r}, "
                        "server_address='127.0.0.1', server_port=5432, "
                        "transaction_read_only='on'."
                    )
                revision = connection.scalar(text("SELECT version_num FROM app.alembic_version"))
                tables = set(
                    connection.execute(
                        text("""
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'app' AND table_type = 'BASE TABLE'
                """)
                    ).scalars()
                )
                user_columns = dict(
                    connection.execute(
                        text("""
                    SELECT column_name, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = 'app' AND table_name = 'users'
                """)
                    ).all()
                )
                role_assignment_columns = set(
                    connection.execute(
                        text("""
                            SELECT column_name
                            FROM information_schema.columns
                            WHERE table_schema = 'app' AND table_name = 'role_assignments'
                        """)
                    ).scalars()
                )
                postgis = connection.execute(
                    text("""
                    SELECT namespace.nspname, extension.extversion
                    FROM pg_extension AS extension
                    JOIN pg_namespace AS namespace ON namespace.oid = extension.extnamespace
                    WHERE extension.extname = 'postgis'
                """)
                ).first()
                schema_usage = connection.scalar(
                    text("SELECT has_schema_privilege(:role, 'app', 'USAGE')"),
                    {"role": RUNTIME_ROLE},
                )
                privilege_rows = connection.execute(
                    text("""
                        SELECT c.relname,
                               has_table_privilege(:role, c.oid, 'SELECT') AS can_select,
                               has_table_privilege(:role, c.oid, 'INSERT') AS can_insert,
                               has_table_privilege(:role, c.oid, 'UPDATE') AS can_update,
                               has_table_privilege(:role, c.oid, 'DELETE') AS can_delete,
                               has_table_privilege(:role, c.oid, 'TRUNCATE') AS can_truncate,
                               has_table_privilege(:role, c.oid, 'REFERENCES') AS can_references,
                               has_table_privilege(:role, c.oid, 'TRIGGER') AS can_trigger,
                               has_table_privilege(:role, c.oid, 'MAINTAIN') AS can_maintain,
                               has_any_column_privilege(:role, c.oid, 'SELECT')
                                   AS can_column_select,
                               has_any_column_privilege(:role, c.oid, 'INSERT')
                                   AS can_column_insert,
                               has_any_column_privilege(:role, c.oid, 'UPDATE')
                                   AS can_column_update,
                               has_any_column_privilege(:role, c.oid, 'REFERENCES')
                                   AS can_column_references
                        FROM pg_class AS c
                        JOIN pg_namespace AS n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'app' AND c.relkind IN ('r', 'p')
                          AND c.relname = ANY(:table_names)
                    """),
                    {"role": RUNTIME_ROLE, "table_names": sorted(EXPECTED_TABLES)},
                ).mappings()
                runtime_table_privileges = {
                    row["relname"]: {
                        "SELECT": row["can_select"],
                        "INSERT": row["can_insert"],
                        "UPDATE": row["can_update"],
                        "DELETE": row["can_delete"],
                        "TRUNCATE": row["can_truncate"],
                        "REFERENCES": row["can_references"],
                        "TRIGGER": row["can_trigger"],
                        "MAINTAIN": row["can_maintain"],
                        "COLUMN SELECT": row["can_column_select"],
                        "COLUMN INSERT": row["can_column_insert"],
                        "COLUMN UPDATE": row["can_column_update"],
                        "COLUMN REFERENCES": row["can_column_references"],
                    }
                    for row in privilege_rows
                }
                geography = connection.execute(
                    text("""
                        SELECT to_regtype('public.geography') IS NOT NULL,
                               to_regtype('geography') = to_regtype('public.geography'),
                               has_type_privilege(:role, 'public.geography', 'USAGE')
                    """),
                    {"role": MIGRATION_ROLE},
                ).one()

                if revision != EXPECTED_REVISION:
                    raise RuntimeError(
                        "krishinetra_auth_test must be at revision 0003_authentication_foundation."
                    )
                if not EXPECTED_TABLES <= tables:
                    missing_tables = ", ".join(sorted(EXPECTED_TABLES - tables))
                    raise RuntimeError(f"Required app tables are missing: {missing_tables}.")
                missing_user_columns = REQUIRED_USER_COLUMNS - user_columns.keys()
                missing_role_columns = REQUIRED_ROLE_ASSIGNMENT_COLUMNS - role_assignment_columns
                if missing_user_columns or missing_role_columns:
                    raise RuntimeError(
                        "Required authentication columns are missing from app tables."
                    )
                if (
                    user_columns["password_hash"] != "YES"
                    or user_columns["phone_verified_at"] != "YES"
                ):
                    raise RuntimeError("Authentication columns must remain nullable.")
                if postgis != ("public", "3.6.2") or geography != (True, True, True):
                    raise RuntimeError("Required PostGIS 3.6.2 geography support is unavailable.")

                missing_privileges = _missing_runtime_privileges(
                    bool(schema_usage), runtime_table_privileges
                )
                if missing_privileges:
                    detail = "; ".join(missing_privileges)
                    raise RuntimeError(
                        f"krishinetra_app lacks required test-database privileges: {detail}. "
                        "No application tests were started."
                    )
    finally:
        # This must be disposed before a runtime-role engine is created.
        migration_engine.dispose()
    return settings


def _missing_runtime_privileges(
    schema_usage: bool,
    table_privileges: dict[str, dict[str, bool]],
) -> list[str]:
    missing: list[str] = []
    if not schema_usage:
        missing.append("USAGE on schema app")
    for table, required_privileges in sorted(REQUIRED_TABLE_PRIVILEGES.items()):
        table_permissions = table_privileges.get(table, {})
        denied = [
            privilege
            for privilege in required_privileges
            if not table_permissions.get(privilege, False)
        ]
        if denied:
            missing.append(f"{', '.join(denied)} on app.{table}")
    for table in sorted(UNRELATED_TABLES):
        table_permissions = table_privileges.get(table, {})
        granted = [
            privilege
            for privilege in ALL_RELATION_PRIVILEGES
            if table_permissions.get(privilege, False)
        ]
        if granted:
            missing.append(f"unexpected {', '.join(granted)} on app.{table}")
    return missing


def _least_privilege_runtime_acl() -> dict[str, dict[str, bool]]:
    return {
        table: {
            privilege: privilege in REQUIRED_TABLE_PRIVILEGES.get(table, ())
            for privilege in ALL_RELATION_PRIVILEGES
        }
        for table in EXPECTED_TABLES
    }


@pytest.fixture(scope="session")
def auth_pg_engine(
    auth_migration_preflight: DatabaseSettings,
) -> Generator[Engine, None, None]:
    """Use only the runtime role for all FastAPI requests and test data."""
    settings = auth_migration_preflight
    password = secure_getpass(f"Password for {RUNTIME_ROLE} on {AUTH_TEST_DATABASE}: ")
    if not password:
        raise ValueError("Password prompt returned no input; refusing database connection.")
    url = runtime_database_url(settings, password)
    del password
    from sqlalchemy import create_engine

    engine = create_engine(
        url,
        connect_args={"connect_timeout": settings.connect_timeout},
        hide_parameters=True,
        pool_pre_ping=True,
    )
    try:
        with engine.connect() as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                database, role, server_address, server_port, read_only = connection.execute(
                    text("""
                        SELECT current_database(), current_user, inet_server_addr()::text,
                               inet_server_port(), current_setting('transaction_read_only')
                    """)
                ).one()
                if (database, role, server_port, read_only) != (
                    AUTH_TEST_DATABASE,
                    RUNTIME_ROLE,
                    5432,
                    "on",
                ) or not _is_exact_ipv4_loopback(server_address):
                    raise RuntimeError(
                        "Runtime preflight refused an unexpected database connection."
                    )
                schema_usage = connection.scalar(
                    text("SELECT has_schema_privilege(current_user, 'app', 'USAGE')")
                )
                privilege_rows = connection.execute(
                    text("""
                        SELECT c.relname,
                               has_table_privilege(current_user, c.oid, 'SELECT') AS can_select,
                               has_table_privilege(current_user, c.oid, 'INSERT') AS can_insert,
                               has_table_privilege(current_user, c.oid, 'UPDATE') AS can_update,
                               has_table_privilege(current_user, c.oid, 'DELETE') AS can_delete,
                               has_table_privilege(current_user, c.oid, 'TRUNCATE') AS can_truncate,
                               has_table_privilege(current_user, c.oid, 'REFERENCES')
                                   AS can_references,
                               has_table_privilege(current_user, c.oid, 'TRIGGER') AS can_trigger,
                               has_table_privilege(current_user, c.oid, 'MAINTAIN') AS can_maintain,
                               has_any_column_privilege(current_user, c.oid, 'SELECT')
                                   AS can_column_select,
                               has_any_column_privilege(current_user, c.oid, 'INSERT')
                                   AS can_column_insert,
                               has_any_column_privilege(current_user, c.oid, 'UPDATE')
                                   AS can_column_update,
                               has_any_column_privilege(current_user, c.oid, 'REFERENCES')
                                   AS can_column_references
                        FROM pg_class AS c
                        JOIN pg_namespace AS n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'app' AND c.relkind IN ('r', 'p')
                          AND c.relname = ANY(:table_names)
                    """),
                    {"table_names": sorted(EXPECTED_TABLES)},
                ).mappings()
                runtime_table_privileges = {
                    row["relname"]: {
                        "SELECT": row["can_select"],
                        "INSERT": row["can_insert"],
                        "UPDATE": row["can_update"],
                        "DELETE": row["can_delete"],
                        "TRUNCATE": row["can_truncate"],
                        "REFERENCES": row["can_references"],
                        "TRIGGER": row["can_trigger"],
                        "MAINTAIN": row["can_maintain"],
                        "COLUMN SELECT": row["can_column_select"],
                        "COLUMN INSERT": row["can_column_insert"],
                        "COLUMN UPDATE": row["can_column_update"],
                        "COLUMN REFERENCES": row["can_column_references"],
                    }
                    for row in privilege_rows
                }
                missing_privileges = _missing_runtime_privileges(
                    bool(schema_usage), runtime_table_privileges
                )
                if missing_privileges:
                    detail = "; ".join(missing_privileges)
                    raise RuntimeError(
                        f"krishinetra_app lacks required test-database privileges: {detail}. "
                        "No application tests were started."
                    )
        yield engine
    finally:
        engine.dispose()


def test_runtime_privilege_check_accepts_required_grants() -> None:
    table_privileges = _least_privilege_runtime_acl()
    assert {
        privilege for privilege, granted in table_privileges["users"].items() if granted
    } == set(REQUIRED_TABLE_PRIVILEGES["users"])
    assert {
        privilege for privilege, granted in table_privileges["role_assignments"].items() if granted
    } == set(REQUIRED_TABLE_PRIVILEGES["role_assignments"])
    assert _missing_runtime_privileges(True, table_privileges) == []


def test_runtime_privilege_check_does_not_require_role_assignment_update() -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges["role_assignments"]["UPDATE"] = False

    assert _missing_runtime_privileges(True, table_privileges) == []


def test_runtime_privilege_check_reports_missing_schema_and_table_grants() -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges["reports"]["SELECT"] = True

    assert _missing_runtime_privileges(False, table_privileges) == [
        "USAGE on schema app",
        "unexpected SELECT on app.reports",
    ]


def test_runtime_privilege_check_reports_all_grants_for_missing_table() -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges.pop("users")

    assert _missing_runtime_privileges(True, table_privileges) == [
        "SELECT, INSERT, UPDATE, DELETE on app.users"
    ]


@pytest.mark.parametrize(
    "table",
    ["reports", "predictions", "crops", "crop_varieties"],
)
def test_runtime_privilege_check_rejects_access_to_unrelated_tables(table: str) -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges[table]["SELECT"] = True

    assert _missing_runtime_privileges(True, table_privileges) == [
        f"unexpected SELECT on app.{table}"
    ]


def test_runtime_privilege_check_rejects_maintenance_privilege_on_reports() -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges["reports"]["MAINTAIN"] = True

    assert _missing_runtime_privileges(True, table_privileges) == [
        "unexpected MAINTAIN on app.reports"
    ]


def test_runtime_privilege_check_rejects_column_access_to_reports() -> None:
    table_privileges = _least_privilege_runtime_acl()
    table_privileges["reports"]["COLUMN SELECT"] = True

    assert _missing_runtime_privileges(True, table_privileges) == [
        "unexpected COLUMN SELECT on app.reports"
    ]


def test_server_address_normalization_accepts_exact_ipv4_loopback() -> None:
    assert _is_exact_ipv4_loopback("127.0.0.1/32")
    assert _is_exact_ipv4_loopback("127.0.0.1")


@pytest.mark.parametrize(
    "address",
    ["127.0.0.2/8", "10.0.0.1/8", "::1/128", None, "invalid-address"],
)
def test_server_address_normalization_rejects_other_addresses(
    address: str | None,
) -> None:
    assert not _is_exact_ipv4_loopback(address)


@pytest.fixture(scope="session")
def auth_session_factory(auth_pg_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=auth_pg_engine, expire_on_commit=False)


@dataclass(frozen=True)
class _TestIdentity:
    phone_number: str
    display_name: str


class _TestIdentityFactory:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._identities: list[_TestIdentity] = []

    def new(self) -> _TestIdentity:
        for _ in range(5000):
            candidate = "+1415" + f"{secrets.randbelow(10_000_000):07d}"
            try:
                phone_number = normalize_phone_number(candidate)
            except ValueError:
                continue
            with self._session_factory() as session:
                exists = session.scalar(select(User.id).where(User.phone_number == phone_number))
            if exists is None and all(
                identity.phone_number != phone_number for identity in self._identities
            ):
                identity = _TestIdentity(
                    phone_number=phone_number,
                    display_name=f"PGAuth-{uuid4().hex}",
                )
                self._identities.append(identity)
                return identity
        raise RuntimeError("Could not allocate a unique test identity.")

    def second_for_phone(self, phone_number: str) -> _TestIdentity:
        identity = _TestIdentity(phone_number, f"PGAuth-{uuid4().hex}")
        self._identities.append(identity)
        return identity

    def cleanup(self) -> int:
        if not self._identities:
            return 0
        pairs = [
            and_(User.phone_number == item.phone_number, User.display_name == item.display_name)
            for item in self._identities
        ]
        with self._session_factory.begin() as session:
            user_ids = list(session.scalars(select(User.id).where(or_(*pairs))))
            if user_ids:
                # Delete only role rows belonging to the uniquely marked test users.
                session.execute(delete(RoleAssignment).where(RoleAssignment.user_id.in_(user_ids)))
                # Do not cascade/delete reports, profiles, or any other related records.
                session.execute(delete(User).where(User.id.in_(user_ids)))
        with self._session_factory() as session:
            remaining = session.scalar(select(func.count()).select_from(User).where(or_(*pairs)))
        if remaining:
            raise AssertionError("Authentication integration test cleanup was incomplete.")
        return len(user_ids)


@pytest.fixture
def auth_test_data(
    auth_session_factory: sessionmaker[Session],
) -> Generator[_TestIdentityFactory, None, None]:
    test_data = _TestIdentityFactory(auth_session_factory)
    yield test_data
    test_data.cleanup()


@pytest.fixture
def auth_client(
    auth_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    application = create_app(
        database_probe=lambda: None,
        session_factory=auth_session_factory,
        auth_token_settings=TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
    )
    with TestClient(application) as client:
        yield client


def _registered_user(session_factory: sessionmaker[Session], identity: _TestIdentity) -> User:
    with session_factory() as session:
        user = session.scalar(
            select(User)
            .options(selectinload(User.role_assignments))
            .where(
                User.phone_number == identity.phone_number,
                User.display_name == identity.display_name,
            )
        )
        assert user is not None
        return user


def test_postgres_registration_persists_argon2_and_farmer_role(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    response = auth_client.post(
        "/api/v1/auth/register",
        json={
            "display_name": identity.display_name,
            "phone_number": identity.phone_number,
            "password": password,
        },
    )

    assert response.status_code == 202
    assert response.json() == {"message": "Registration request received."}
    user = _registered_user(auth_session_factory, identity)
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(password, user.password_hash)
    assert user.phone_verified_at is None
    assert [assignment.role for assignment in user.role_assignments] == ["farmer"]


def test_postgres_duplicate_phone_is_uniform_and_preserves_account(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    initial = auth_client.post(
        "/api/v1/auth/register",
        json={
            "display_name": identity.display_name,
            "phone_number": identity.phone_number,
            "password": password,
            "preferred_language": "en",
        },
    )
    assert initial.status_code == 202
    user = _registered_user(auth_session_factory, identity)
    snapshot = (user.id, user.display_name, user.password_hash, user.preferred_language)
    original_roles = [assignment.role for assignment in user.role_assignments]

    duplicate = auth_client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Different test name",
            "phone_number": identity.phone_number,
            "password": _test_password(),
            "preferred_language": "kn",
        },
    )
    assert duplicate.status_code == initial.status_code
    assert duplicate.json() == initial.json()

    preserved = _registered_user(auth_session_factory, identity)
    assert (
        preserved.id,
        preserved.display_name,
        preserved.password_hash,
        preserved.preferred_language,
    ) == snapshot
    assert [assignment.role for assignment in preserved.role_assignments] == original_roles


def test_postgres_login_returns_valid_signed_jwt(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": identity.display_name,
                "phone_number": identity.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )
    user = _registered_user(auth_session_factory, identity)

    response = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": identity.phone_number,
            "password": password,
        },
    )
    assert response.status_code == 200
    assert response.json()["expires_in"] == 900
    assert decode_access_token(response.json()["access_token"], TOKEN_SETTINGS) == user.id


def test_postgres_login_failures_are_generic(
    auth_client: TestClient,
    auth_test_data: _TestIdentityFactory,
) -> None:
    registered = auth_test_data.new()
    unknown = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": registered.display_name,
                "phone_number": registered.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )

    wrong_password = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": registered.phone_number,
            "password": _test_password(),
        },
    )
    unknown_user = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": unknown.phone_number,
            "password": _test_password(),
        },
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert (
        wrong_password.json()
        == unknown_user.json()
        == {"detail": "Invalid phone number or password."}
    )


def test_postgres_unverified_phone_can_login(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": identity.display_name,
                "phone_number": identity.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )
    user = _registered_user(auth_session_factory, identity)
    assert user.phone_verified_at is None

    response = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": identity.phone_number,
            "password": password,
        },
    )
    assert response.status_code == 200


def test_postgres_me_loads_live_roles_and_accepts_valid_token(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": identity.display_name,
                "phone_number": identity.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )
    user = _registered_user(auth_session_factory, identity)
    login = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": identity.phone_number,
            "password": password,
        },
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    first = auth_client.get("/api/v1/auth/me", headers=headers)
    assert first.status_code == 200
    assert first.json()["roles"] == ["farmer"]

    with auth_session_factory.begin() as session:
        session.add(RoleAssignment(user_id=user.id, role="expert"))
    updated = auth_client.get("/api/v1/auth/me", headers=headers)
    assert updated.status_code == 200
    assert updated.json()["roles"] == ["expert", "farmer"]


def test_postgres_me_rejects_expired_and_tampered_tokens(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": identity.display_name,
                "phone_number": identity.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )
    user = _registered_user(auth_session_factory, identity)
    login = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": identity.phone_number,
            "password": password,
        },
    )
    valid_token = login.json()["access_token"]
    expired_token = create_access_token(
        user.id, TOKEN_SETTINGS, issued_at=datetime.now(UTC) - timedelta(minutes=16)
    )
    token_parts = valid_token.split(".")
    signature = token_parts[2]
    token_parts[2] = ("A" if signature[0] != "A" else "B") + signature[1:]
    tampered_token = ".".join(token_parts)

    expired = auth_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    tampered = auth_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered_token}"}
    )
    assert expired.status_code == tampered.status_code == 401


def test_postgres_me_rejects_inactive_user(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    assert (
        auth_client.post(
            "/api/v1/auth/register",
            json={
                "display_name": identity.display_name,
                "phone_number": identity.phone_number,
                "password": password,
            },
        ).status_code
        == 202
    )
    user = _registered_user(auth_session_factory, identity)
    token = auth_client.post(
        "/api/v1/auth/login",
        json={
            "phone_number": identity.phone_number,
            "password": password,
        },
    ).json()["access_token"]

    with auth_session_factory.begin() as session:
        session.get(User, user.id).is_active = False
    try:
        response = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
    finally:
        with auth_session_factory.begin() as session:
            existing = session.get(User, user.id)
            if existing is not None:
                existing.is_active = True


def test_postgres_farmer_role_failure_rolls_back_registration(
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity = auth_test_data.new()
    password = _test_password()
    original_assignment = auth_service.RoleAssignment
    attempted_user_ids: list[UUID] = []

    def invalid_role_assignment(**values: object) -> RoleAssignment:
        user_id = values["user_id"]
        assert isinstance(user_id, UUID)
        attempted_user_ids.append(user_id)
        return original_assignment(user_id=user_id, role="invalid-role")

    monkeypatch.setattr(auth_service, "RoleAssignment", invalid_role_assignment)
    with pytest.raises(RegistrationConflict):
        with auth_session_factory() as session:
            register_user(
                session,
                display_name=identity.display_name,
                phone_number=identity.phone_number,
                password=password,
                preferred_language="en",
            )
    assert len(attempted_user_ids) == 1
    with auth_session_factory() as session:
        assert (
            session.scalar(
                select(User.id).where(
                    or_(
                        User.id == attempted_user_ids[0],
                        and_(
                            User.phone_number == identity.phone_number,
                            User.display_name == identity.display_name,
                        ),
                    )
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(RoleAssignment.id).where(RoleAssignment.user_id == attempted_user_ids[0])
            )
            is None
        )


def test_postgres_concurrent_duplicate_registration_has_one_winner(
    auth_session_factory: sessionmaker[Session],
    auth_test_data: _TestIdentityFactory,
) -> None:
    first = auth_test_data.new()
    second = auth_test_data.second_for_phone(first.phone_number)
    password = _test_password()
    barrier = Barrier(2)

    def attempt(identity: _TestIdentity) -> tuple[str, UUID | None]:
        barrier.wait(timeout=20)
        with auth_session_factory() as session:
            try:
                registered = register_user(
                    session,
                    display_name=identity.display_name,
                    phone_number=identity.phone_number,
                    password=password,
                    preferred_language="en",
                )
                return "created", registered.user_id
            except RegistrationConflict:
                return "duplicate", None

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(attempt, (first, second)))
    assert sorted(outcome for outcome, _ in outcomes) == ["created", "duplicate"]
    with auth_session_factory() as session:
        users = list(session.scalars(select(User).where(User.phone_number == first.phone_number)))
        assert len(users) == 1
        assert [assignment.role for assignment in users[0].role_assignments] == ["farmer"]
