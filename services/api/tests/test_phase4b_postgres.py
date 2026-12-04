"""Opt-in PostgreSQL integration tests for Phase 4B farmer profile and crop workflows.

Targets ONLY krishinetra_auth_test using krishinetra_migrator inside a rolled-back
transaction, matching the safety checks in test_models_postgres.py.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    AuthTokenSettings,
    DatabaseSettings,
    RuntimeSecuritySettings,
    migration_database_url,
)
from krishinetra_api.db.postgres_test_safety import (
    AUTH_TEST_DATABASE,
    prompted_migration_url,
    validate_postgres_test_target,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models import Crop, CropVariety, Report, RoleAssignment, User
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.crops import (
    CropNotFound,
    InvalidCropSelection,
    validate_crop_selection,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("KRISHINETRA_RUN_POSTGRES_TESTS") != "1",
    reason="Set KRISHINETRA_RUN_POSTGRES_TESTS=1 to opt into krishinetra_auth_test.",
)

EXPECTED_REVISION = "0003_authentication_foundation"
DOMAIN_TABLES = (
    "users",
    "role_assignments",
    "farmer_profiles",
    "crops",
    "crop_varieties",
    "reports",
    "predictions",
)
TOKEN_SETTINGS = AuthTokenSettings(signing_secret=secrets.token_urlsafe(48), _env_file=None)


@pytest.fixture(scope="module")
def pg_connection():
    safe_host = validate_postgres_test_target(
        AUTH_TEST_DATABASE, os.environ.get("KRISHINETRA_DB_HOST")
    )
    if safe_host != "127.0.0.1":
        pytest.fail("PostgreSQL integration tests require host 127.0.0.1.")
    settings = DatabaseSettings(name=AUTH_TEST_DATABASE, host=safe_host)
    url = prompted_migration_url(settings, secure_getpass, migration_database_url)
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    connection = engine.connect()
    try:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            database_name, role, server_address, server_port, read_only = connection.execute(
                text("""
                    SELECT current_database(), current_user, inet_server_addr()::text,
                           inet_server_port(), current_setting('transaction_read_only')
                """)
            ).one()
            try:
                server_ip = ipaddress.ip_interface(server_address).ip
            except ValueError:
                server_ip = None
            if (
                database_name != AUTH_TEST_DATABASE
                or role != MIGRATION_ROLE
                or server_ip != ipaddress.IPv4Address("127.0.0.1")
                or server_port != 5432
                or read_only != "on"
            ):
                pytest.fail("Integration-test database preflight refused an unexpected target.")

            revision = connection.scalar(text("SELECT version_num FROM app.alembic_version"))
            tables = set(
                connection.execute(
                    text("""
                        SELECT table_name FROM information_schema.tables
                        WHERE table_schema = 'app' AND table_type = 'BASE TABLE'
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
            if revision != EXPECTED_REVISION:
                pytest.fail(f"krishinetra_auth_test must be at revision {EXPECTED_REVISION}.")
            if not set(DOMAIN_TABLES) <= tables:
                pytest.fail("Required application tables are missing from app.")
            if postgis != ("public", "3.6.2"):
                pytest.fail("krishinetra_auth_test must have PostGIS 3.6.2 in public.")

        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def _make_pg_client(pg_connection) -> tuple[TestClient, Session]:
    session = Session(bind=pg_connection, join_transaction_mode="create_savepoint")

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    application = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
    )
    application.dependency_overrides[get_db] = override_get_db
    return TestClient(application), session


def test_postgres_farmer_profile_crud_isolation_and_constraints(pg_connection) -> None:
    client, session = _make_pg_client(pg_connection)
    try:
        farmer = User(
            id=uuid4(),
            display_name="PG Farmer",
            phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
            preferred_language="kn",
            is_active=True,
        )
        farmer.role_assignments.append(RoleAssignment(role="farmer"))

        expert = User(
            id=uuid4(),
            display_name="PG Expert",
            phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
            preferred_language="en",
            is_active=True,
        )
        expert.role_assignments.append(RoleAssignment(role="expert"))

        session.add_all([farmer, expert])
        session.flush()
        session.commit()

        farmer_headers = {
            "Authorization": f"Bearer {create_access_token(farmer.id, TOKEN_SETTINGS)}"
        }
        expert_headers = {
            "Authorization": f"Bearer {create_access_token(expert.id, TOKEN_SETTINGS)}"
        }

        assert client.get("/api/v1/farmers/me", headers=expert_headers).status_code == 403
        assert client.get("/api/v1/farmers/me", headers=farmer_headers).status_code == 404

        created = client.post(
            "/api/v1/farmers/me",
            headers=farmer_headers,
            json={
                "farm_name": "Nandi Farm",
                "village": "Devanahalli",
                "district": "Bengaluru Rural",
            },
        )
        assert created.status_code == 201
        assert created.json()["state"] == "Karnataka"

        assert (
            client.post(
                "/api/v1/farmers/me",
                headers=farmer_headers,
                json={"district": "Mandya"},
            ).status_code
            == 409
        )

        updated = client.put(
            "/api/v1/farmers/me",
            headers=farmer_headers,
            json={
                "farm_name": "Nandi Organic Farm",
                "village": "Vijayapura",
                "taluk": "Devanahalli",
                "district": "Bengaluru Rural",
                "state": "Karnataka",
                "display_name": "PG Farmer Updated",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["farm_name"] == "Nandi Organic Farm"
        assert updated.json()["display_name"] == "PG Farmer Updated"
    finally:
        session.close()


def test_postgres_crop_catalogue_and_cross_crop_constraints(pg_connection) -> None:
    client, session = _make_pg_client(pg_connection)
    try:
        suffix = uuid4().hex[:8]
        tomato = Crop(
            id=uuid4(),
            code=f"tomato_{suffix}",
            name_en=f"Tomato {suffix}",
            name_kn="ಟೊಮೆಟೊ",
            is_active=True,
        )
        maize = Crop(
            id=uuid4(),
            code=f"maize_{suffix}",
            name_en=f"Maize {suffix}",
            name_kn="ಮೆಕ್ಕೆಜೋಳ",
            is_active=True,
        )
        inactive_crop = Crop(
            id=uuid4(),
            code=f"inactive_{suffix}",
            name_en=f"Inactive {suffix}",
            name_kn="ನಿಷ್ಕ್ರಿಯ",
            is_active=False,
        )
        t_var = CropVariety(
            id=uuid4(),
            crop=tomato,
            code="arka",
            name_en="Arka Rakshak",
            name_kn="ಅರ್ಕಾ",
            is_active=True,
        )
        t_inactive_var = CropVariety(
            id=uuid4(),
            crop=tomato,
            code="retired",
            name_en="Retired",
            name_kn="ನಿವೃತ್ತ",
            is_active=False,
        )
        m_var = CropVariety(
            id=uuid4(),
            crop=maize,
            code="nah",
            name_en="NAH 1137",
            name_kn="ಎನ್‌ಎಎಚ್",
            is_active=True,
        )
        farmer = User(id=uuid4(), display_name="Crop Tester")
        session.add_all([tomato, maize, inactive_crop, t_var, t_inactive_var, m_var, farmer])
        session.flush()
        session.commit()

        listed = client.get("/api/v1/crops", params={"q": suffix})
        assert listed.status_code == 200
        assert listed.json()["total"] == 2
        assert [item["code"] for item in listed.json()["items"]] == [
            f"maize_{suffix}",
            f"tomato_{suffix}",
        ]

        assert client.get(f"/api/v1/crops/{inactive_crop.id}").status_code == 404

        varieties = client.get(f"/api/v1/crops/{tomato.id}/varieties")
        assert varieties.status_code == 200
        assert [item["code"] for item in varieties.json()["items"]] == ["arka"]

        selected_crop, selected_var = validate_crop_selection(
            session, crop_id=tomato.id, crop_variety_id=t_var.id
        )
        assert selected_crop.id == tomato.id
        assert selected_var is not None and selected_var.id == t_var.id

        with pytest.raises(CropNotFound):
            validate_crop_selection(session, crop_id=inactive_crop.id)
        with pytest.raises(InvalidCropSelection):
            validate_crop_selection(session, crop_id=tomato.id, crop_variety_id=m_var.id)
        with pytest.raises(InvalidCropSelection):
            validate_crop_selection(session, crop_id=tomato.id, crop_variety_id=t_inactive_var.id)

        # Verify database composite foreign key remains effective.
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                session.add(
                    Report(
                        submitted_by_user_id=farmer.id,
                        crop_id=tomato.id,
                        crop_variety_id=m_var.id,
                        submission_type="disease",
                    )
                )
                session.flush()
    finally:
        session.close()
