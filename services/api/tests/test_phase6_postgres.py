"""Opt-in PostgreSQL integration tests for Phase 6 predictions workflow.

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
from ml.training.model import ModelArtifactMetadata
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    AuthTokenSettings,
    DatabaseSettings,
    ImageStorageSettings,
    ModelInferenceSettings,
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
from krishinetra_api.models import Crop, Prediction, RoleAssignment, User
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.inference import InferenceOutput, build_inference_output
from krishinetra_api.services.preprocessing import PreprocessedImage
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


class _PostgresTestClassifier:
    def __init__(self, crop_code: str) -> None:
        self._metadata = ModelArtifactMetadata(
            model_name="krishinetra-pg-test-classifier",
            model_version="0.1.0",
            architecture="mobilenet_v3_small",
            task="disease",
            image_size=64,
            normalization_mean=(0.485, 0.456, 0.406),
            normalization_std=(0.229, 0.224, 0.225),
            supported_crops=(crop_code,),
            class_labels=(f"{crop_code}__early_blight", f"{crop_code}__healthy"),
            class_to_crop={
                f"{crop_code}__early_blight": crop_code,
                f"{crop_code}__healthy": crop_code,
            },
            class_to_disease={
                f"{crop_code}__early_blight": "early_blight",
                f"{crop_code}__healthy": "healthy",
            },
            confidence_threshold=0.70,
            calibration_evaluated=False,
            created_at="2026-01-01T00:00:00+00:00",
        )

    @property
    def metadata(self) -> ModelArtifactMetadata:
        return self._metadata

    def predict(
        self,
        preprocessed: PreprocessedImage,
        *,
        crop_code: str,
        submission_type: str,
        confidence_threshold: float,
    ) -> InferenceOutput:
        assert preprocessed.shape == (1, 3, 64, 64)
        return build_inference_output(
            metadata=self._metadata,
            probabilities=[0.89, 0.11],
            crop_code=crop_code,
            submission_type=submission_type,
            confidence_threshold=confidence_threshold,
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


def test_postgres_prediction_persistence_and_retrieval(pg_connection, tmp_path: Path) -> None:
    session = Session(bind=pg_connection, join_transaction_mode="create_savepoint")
    storage = LocalImageStorage(tmp_path)
    storage_settings = ImageStorageSettings(local_root=tmp_path)

    suffix = uuid4().hex[:8]
    crop_code = f"tom_{suffix}"
    classifier = _PostgresTestClassifier(crop_code)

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
        disease_classifier=classifier,
        model_inference_settings=ModelInferenceSettings(confidence_threshold=0.70),
    )
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    try:
        farmer = User(
            id=uuid4(),
            display_name="PG Predict Farmer",
            phone_number=f"+1415{secrets.randbelow(10_000_000):07d}",
            preferred_language="en",
            is_active=True,
        )
        farmer.role_assignments.append(RoleAssignment(role="farmer"))
        crop = Crop(
            id=uuid4(),
            code=crop_code,
            name_en="Tomato",
            name_kn="ಟೊಮೆಟೊ",
            is_active=True,
        )
        session.add_all([farmer, crop])
        session.flush()
        session.commit()

        headers = {"Authorization": f"Bearer {create_access_token(farmer.id, TOKEN_SETTINGS)}"}
        created = client.post(
            "/api/v1/reports",
            headers=headers,
            json={"crop_id": str(crop.id), "submission_type": "disease"},
        )
        assert created.status_code == 201
        report_id = UUID(created.json()["id"])

        uploaded = client.post(
            f"/api/v1/reports/{report_id}/image",
            headers=headers,
            files={"file": ("leaf.png", _valid_png(), "image/png")},
        )
        assert uploaded.status_code == 201

        predicted = client.post(f"/api/v1/reports/{report_id}/predict", headers=headers)
        assert predicted.status_code == 200
        pred_id = UUID(predicted.json()["id"])
        assert predicted.json()["predicted_class"] == f"{crop_code}__early_blight"
        assert predicted.json()["severity"]["status"] == "not_assessed"

        # Repeated run uses the unique (report_id, task, model_name, model_version) record.
        repeat = client.post(f"/api/v1/reports/{report_id}/predict", headers=headers)
        assert repeat.status_code == 200
        assert UUID(repeat.json()["id"]) == pred_id

        fetched = client.get(f"/api/v1/reports/{report_id}/prediction", headers=headers)
        assert fetched.status_code == 200
        assert UUID(fetched.json()["id"]) == pred_id

        persisted = session.scalars(
            select(Prediction).where(Prediction.report_id == report_id)
        ).all()
        assert len(persisted) == 1
        assert persisted[0].id == pred_id
    finally:
        session.close()
