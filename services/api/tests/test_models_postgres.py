"""Opt-in PostgreSQL/PostGIS integration tests against krishinetra_test only.

Provision the separate test database and its app schema/PostGIS extension first.
The fixture checks for existing domain tables, creates them inside a transaction,
and rolls the transaction back so the test database is left unchanged.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest

pytest.importorskip("geoalchemy2")

from geoalchemy2.elements import WKTElement
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.core.config import DatabaseSettings, migration_database_url
from krishinetra_api.db.base import Base
from krishinetra_api.db.postgres_test_safety import (
    APPROVED_TEST_DATABASE,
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
        APPROVED_TEST_DATABASE, os.environ.get("KRISHINETRA_DB_HOST")
    )
    settings = DatabaseSettings(name=APPROVED_TEST_DATABASE, host=safe_host)

    url = prompted_migration_url(settings, secure_getpass, migration_database_url)
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        database_name = connection.scalar(text("SELECT current_database()"))
        if database_name != APPROVED_TEST_DATABASE:
            pytest.fail("Integration tests refused a database other than krishinetra_test.")
        if not connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'app')")
        ):
            pytest.fail("krishinetra_test must already contain the app schema.")
        if not connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis')")
        ):
            pytest.fail(
                "krishinetra_test must have PostGIS enabled; tests never install extensions."
            )

        existing = (
            connection.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'app' AND tablename = ANY(:table_names)"
                ),
                {"table_names": list(DOMAIN_TABLES)},
            )
            .scalars()
            .all()
        )
        if existing:
            pytest.fail(
                "krishinetra_test contains pre-existing domain tables; refusing to modify them."
            )

        Base.metadata.create_all(connection)
        yield connection
    finally:
        transaction.rollback()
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
