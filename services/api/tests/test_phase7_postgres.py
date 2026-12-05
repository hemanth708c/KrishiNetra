"""Opt-in PostgreSQL + PostGIS integration tests for Phase 7 workflows.

Targets ONLY krishinetra_auth_test using krishinetra_migrator inside a rolled-back
transaction, matching the safety checks in test_models_postgres.py.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
from collections.abc import Generator
from datetime import UTC, datetime
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    AuthTokenSettings,
    DatabaseSettings,
    RuntimeSecuritySettings,
    WeatherSettings,
    migration_database_url,
)
from krishinetra_api.db.postgres_test_safety import (
    AUTH_TEST_DATABASE,
    prompted_migration_url,
    validate_postgres_test_target,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models import Crop, FarmerProfile, Report, RoleAssignment, User
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.geospatial import (
    get_disease_intelligence_summary,
    get_spatial_disease_hotspots,
)
from krishinetra_api.services.location import resolve_farmer_weather_location
from krishinetra_api.services.weather import OpenMeteoWeatherService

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
            if revision != EXPECTED_REVISION or not set(DOMAIN_TABLES) <= tables:
                pytest.fail("krishinetra_auth_test schema preflight failed.")

        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def _mock_weather_service() -> OpenMeteoWeatherService:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if "daily" in str(request.url):
            return httpx2.Response(
                200,
                json={
                    "timezone": "Asia/Kolkata",
                    "timezone_abbreviation": "IST",
                    "daily": {
                        "time": [f"2026-12-0{i}" for i in range(4, 10)] + ["2026-12-10"],
                        "weather_code": [61] * 7,
                        "temperature_2m_max": [23.0] * 7,
                        "temperature_2m_min": [16.0] * 7,
                        "precipitation_sum": [2.0] * 7,
                        "relative_humidity_2m_mean": [85] * 7,
                    },
                },
            )
        return httpx2.Response(
            200,
            json={
                "timezone": "Asia/Kolkata",
                "timezone_abbreviation": "IST",
                "current": {
                    "time": "2026-12-04T16:00",
                    "temperature_2m": 20.5,
                    "relative_humidity_2m": 88,
                    "precipitation": 2.0,
                    "wind_speed_10m": 10.0,
                    "weather_code": 61,
                },
            },
        )

    return OpenMeteoWeatherService(WeatherSettings(), transport=httpx2.MockTransport(handler))


def test_postgres_postgis_geospatial_weather_and_insights(pg_connection) -> None:
    session = Session(bind=pg_connection, join_transaction_mode="create_savepoint")

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    app = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
        weather_service=_mock_weather_service(),
    )
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    try:
        suffix = uuid4().hex[:8]
        district_name = f"District_{suffix}"
        crop = Crop(
            id=uuid4(),
            code=f"tom_{suffix}",
            name_en="Tomato",
            name_kn="ಟೊಮೆಟೊ",
            is_active=True,
        )
        farmers: list[User] = []
        for idx in range(3):
            u = User(
                id=uuid4(),
                display_name=f"PG Geo Farmer {idx}",
                phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
                preferred_language="en",
                is_active=True,
            )
            u.role_assignments.append(RoleAssignment(role="farmer"))
            u.farmer_profile = FarmerProfile(
                id=uuid4(),
                district=district_name,
                state="Karnataka",
            )
            farmers.append(u)

        session.add(crop)
        session.add_all(farmers)
        session.flush()

        now = datetime.now(UTC)
        for idx in range(5):
            owner = farmers[idx % 3]
            session.add(
                Report(
                    id=uuid4(),
                    submitted_by_user_id=owner.id,
                    crop_id=crop.id,
                    submission_type="disease",
                    status="submitted",
                    location=WKTElement("POINT(77.5946 12.9716)", srid=4326),
                    submitted_at=now,
                )
            )
        session.flush()
        session.commit()

        resolved = resolve_farmer_weather_location(session, user_id=farmers[0].id)
        assert abs(resolved.latitude - 12.9716) < 1e-4
        assert abs(resolved.longitude - 77.5946) < 1e-4

        summary = get_disease_intelligence_summary(session, window_days=30, district=district_name)
        assert summary.status == "available"
        assert summary.total_reports_current_window == 5
        assert summary.reports_with_spatial_location == 5

        hotspots = get_spatial_disease_hotspots(session, window_days=30, min_reports=5)
        assert hotspots.status == "available"
        assert len(hotspots.hotspots) >= 1
        assert hotspots.hotspots[0].distinct_farmer_count >= 2

        headers = {"Authorization": f"Bearer {create_access_token(farmers[0].id, TOKEN_SETTINGS)}"}
        weather_res = client.get("/api/v1/weather/current", headers=headers)
        assert weather_res.status_code == 200
        assert "12.9716" not in weather_res.text

        hotspots_res = client.get("/api/v1/geospatial/hotspots", headers=headers)
        assert hotspots_res.status_code == 200
        assert hotspots_res.json()["status"] == "available"
    finally:
        session.close()
