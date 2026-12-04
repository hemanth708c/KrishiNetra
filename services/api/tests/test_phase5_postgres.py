"""Opt-in PostgreSQL integration tests for Phase 5 reporting and image workflows.

Targets ONLY krishinetra_auth_test using krishinetra_migrator inside a rolled-back
transaction, matching the safety checks in test_models_postgres.py.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
import struct
import zlib
from collections.abc import Generator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    AuthTokenSettings,
    DatabaseSettings,
    ImageStorageSettings,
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
from krishinetra_api.models import Crop, CropVariety, RoleAssignment, User
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.storage import LocalImageStorage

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


def _valid_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x01\x02\x03\x04\x05\x06\x00\x01\x02\x03\x04\x05\x06")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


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


def test_postgres_reports_and_private_image_workflow(pg_connection, tmp_path: Path) -> None:
    session = Session(bind=pg_connection, join_transaction_mode="create_savepoint")
    storage = LocalImageStorage(tmp_path)
    storage_settings = ImageStorageSettings(local_root=tmp_path)

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    app = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
        image_storage=storage,
        image_storage_settings=storage_settings,
    )
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    try:
        farmer_a = User(
            id=uuid4(),
            display_name="PG Report Farmer A",
            phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
            preferred_language="en",
            is_active=True,
        )
        farmer_a.role_assignments.append(RoleAssignment(role="farmer"))
        farmer_b = User(
            id=uuid4(),
            display_name="PG Report Farmer B",
            phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
            preferred_language="kn",
            is_active=True,
        )
        farmer_b.role_assignments.append(RoleAssignment(role="farmer"))

        suffix = uuid4().hex[:8]
        tomato = Crop(
            id=uuid4(),
            code=f"tom_{suffix}",
            name_en="Tomato",
            name_kn="ಟೊಮೆಟೊ",
            is_active=True,
        )
        maize = Crop(
            id=uuid4(),
            code=f"mai_{suffix}",
            name_en="Maize",
            name_kn="ಮೆಕ್ಕೆಜೋಳ",
            is_active=True,
        )
        t_var = CropVariety(
            id=uuid4(),
            crop=tomato,
            code="arka",
            name_en="Arka",
            name_kn="ಅರ್ಕಾ",
            is_active=True,
        )
        m_var = CropVariety(
            id=uuid4(),
            crop=maize,
            code="nah",
            name_en="NAH",
            name_kn="ಎನ್‌ಎಎಚ್",
            is_active=True,
        )
        session.add_all([farmer_a, farmer_b, tomato, maize, t_var, m_var])
        session.flush()
        session.commit()

        headers_a = {"Authorization": f"Bearer {create_access_token(farmer_a.id, TOKEN_SETTINGS)}"}
        headers_b = {"Authorization": f"Bearer {create_access_token(farmer_b.id, TOKEN_SETTINGS)}"}

        assert (
            client.post(
                "/api/v1/reports",
                headers=headers_a,
                json={
                    "crop_id": str(tomato.id),
                    "crop_variety_id": str(m_var.id),
                    "submission_type": "disease",
                },
            ).status_code
            == 422
        )

        created = client.post(
            "/api/v1/reports",
            headers=headers_a,
            json={
                "crop_id": str(tomato.id),
                "crop_variety_id": str(t_var.id),
                "submission_type": "disease",
                "description": "Leaf spots",
            },
        )
        assert created.status_code == 201
        report_id = UUID(created.json()["id"])

        png = _valid_png()
        uploaded = client.post(
            f"/api/v1/reports/{report_id}/image",
            headers=headers_a,
            files={"file": ("leaf.png", png, "image/png")},
        )
        assert uploaded.status_code == 201
        assert client.get(f"/api/v1/reports/{report_id}/image", headers=headers_a).content == png
        assert (
            client.get(f"/api/v1/reports/{report_id}/image", headers=headers_b).status_code == 404
        )
    finally:
        session.close()
