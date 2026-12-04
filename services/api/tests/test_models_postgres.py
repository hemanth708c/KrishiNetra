"""Opt-in PostgreSQL/PostGIS integration tests against krishinetra_auth_test only.

The migrated app schema and PostGIS extension must already exist. The fixture
checks them read-only, runs test rows inside a transaction, then rolls it back.
"""

from __future__ import annotations

import ipaddress
import os
from uuid import uuid4

import pytest

pytest.importorskip("geoalchemy2")

from geoalchemy2.elements import WKTElement
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.core.config import MIGRATION_ROLE, DatabaseSettings, migration_database_url
from krishinetra_api.db.postgres_test_safety import (
    AUTH_TEST_DATABASE,
    prompted_migration_url,
    validate_postgres_test_target,
)
from krishinetra_api.models import (
    Crop,
    CropVariety,
    FarmerProfile,
    Prediction,
    Report,
    RoleAssignment,
    User,
)
from krishinetra_api.security.prompts import secure_getpass

pytestmark = pytest.mark.skipif(
    os.environ.get("KRISHINETRA_RUN_POSTGRES_TESTS") != "1",
    reason="Set KRISHINETRA_RUN_POSTGRES_TESTS=1 to opt into the isolated Postgres test database.",
)

DOMAIN_TABLES = (
    "users",
    "role_assignments",
    "farmer_profiles",
    "crops",
    "crop_varieties",
    "reports",
    "predictions",
)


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
            if revision != "0003_authentication_foundation":
                pytest.fail(
                    "krishinetra_auth_test must be at revision 0003_authentication_foundation."
                )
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


def test_postgres_constraints_and_model_relationships(pg_connection) -> None:
    user = User(display_name="Test Farmer", email=f"{uuid4()}@example.invalid")
    user.role_assignments.append(RoleAssignment(role="farmer"))
    profile = FarmerProfile(village="Example Village", district="Bengaluru Rural")
    user.farmer_profile = profile

    crop = Crop(code=f"test-{uuid4().hex[:12]}", name_en="Test crop", name_kn="ಪರೀಕ್ಷೆ")
    variety = CropVariety(
        crop=crop,
        code=f"v-{uuid4().hex[:8]}",
        name_en="Test variety",
        name_kn="ಪರೀಕ್ಷೆ",
    )
    report = Report(
        submitted_by=user,
        crop=crop,
        crop_variety=variety,
        submission_type="pest",
        location=WKTElement("POINT(77.5946 12.9716)", srid=4326),
    )
    report.predictions.append(
        Prediction(
            task="pest",
            model_name="integration-test",
            model_version="test-1",
            status="completed",
            class_label="test-pest",
            confidence=0.8750,
            result_payload={"scores": {"test-pest": 0.875}},
        )
    )

    with Session(pg_connection) as session:
        session.add(report)
        session.flush()
        assert report.submitted_by.display_name == "Test Farmer"
        assert report.predictions[0].report is report
        assert (
            pg_connection.scalar(
                text("SELECT ST_SRID(location::geometry) FROM app.reports WHERE id = :id"),
                {"id": str(report.id)},
            )
            == 4326
        )
        assert pg_connection.scalar(
            text(
                "SELECT ST_DWithin(location, ST_GeogFromText(:point), 1000) "
                "FROM app.reports WHERE id = :id"
            ),
            {"point": "SRID=4326;POINT(77.5946 12.9716)", "id": str(report.id)},
        )


def test_postgres_rejects_cross_crop_variety(pg_connection) -> None:
    crop_a = Crop(code=f"a-{uuid4().hex[:10]}", name_en="A", name_kn="ಎ")
    crop_b = Crop(code=f"b-{uuid4().hex[:10]}", name_en="B", name_kn="ಬಿ")
    variety_b = CropVariety(
        crop=crop_b, code=f"v-{uuid4().hex[:8]}", name_en="B variety", name_kn="ಬಿ"
    )
    user = User(display_name="Test Farmer")

    with Session(pg_connection) as session:
        session.add_all([crop_a, crop_b, variety_b, user])
        session.flush()

        with pytest.raises(IntegrityError):
            with session.begin_nested():
                invalid_report = Report(submission_type="disease")
                session.add(invalid_report)
                invalid_report.submitted_by = user
                invalid_report.crop = crop_a
                invalid_report.crop_variety = variety_b
                session.flush()

        assert session.is_active
        session.add(User(display_name="Transaction remains usable"))
        session.flush()
