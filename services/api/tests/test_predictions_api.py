"""Tests for Phase 6 disease prediction API endpoints and persistence workflows."""

from __future__ import annotations

import struct
import zlib
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from ml.training.model import ModelArtifactMetadata
from sqlalchemy import BinaryExpression, Select
from sqlalchemy.orm import Session

from krishinetra_api.core.config import (
    AuthTokenSettings,
    ImageStorageSettings,
    ModelInferenceSettings,
    RuntimeSecuritySettings,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.crop import Crop, CropVariety
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.inference import InferenceOutput, build_inference_output
from krishinetra_api.services.preprocessing import PreprocessedImage
from krishinetra_api.services.storage import LocalImageStorage

_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="p" * 40)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _valid_png(width: int = 4, height: int = 4) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x10\x80\x20" * width) for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )


class FakeDiseaseClassifier:
    """Deterministic in-memory classifier test double matching CropDiseaseClassifier."""

    def __init__(
        self,
        *,
        probabilities: list[float] | None = None,
        model_version: str = "0.1.0",
    ) -> None:
        self._probabilities = probabilities or [0.91, 0.06, 0.03]
        self._metadata = ModelArtifactMetadata(
            model_name="krishinetra-disease-classifier",
            model_version=model_version,
            architecture="mobilenet_v3_small",
            task="disease",
            image_size=64,
            normalization_mean=(0.485, 0.456, 0.406),
            normalization_std=(0.229, 0.224, 0.225),
            supported_crops=("tomato", "maize"),
            class_labels=("tomato__early_blight", "tomato__healthy", "maize__healthy"),
            class_to_crop={
                "tomato__early_blight": "tomato",
                "tomato__healthy": "tomato",
                "maize__healthy": "maize",
            },
            class_to_disease={
                "tomato__early_blight": "early_blight",
                "tomato__healthy": "healthy",
                "maize__healthy": "healthy",
            },
            confidence_threshold=0.70,
            calibration_evaluated=False,
            created_at="2026-01-01T00:00:00+00:00",
        )
        self.predict_calls = 0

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
        assert preprocessed.shape == (1, 3, self._metadata.image_size, self._metadata.image_size)
        assert preprocessed.dtype == "float32"
        self.predict_calls += 1
        return build_inference_output(
            metadata=self._metadata,
            probabilities=self._probabilities,
            crop_code=crop_code,
            submission_type=submission_type,
            confidence_threshold=confidence_threshold,
        )


class PredictionMemorySession:
    """In-memory SQLAlchemy-like session fake for Phase 6 route tests."""

    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.crops: dict[UUID, Crop] = {}
        self.varieties: dict[UUID, CropVariety] = {}
        self.reports: dict[UUID, Report] = {}
        self.predictions: dict[UUID, Prediction] = {}
        self.pending: list[object] = []
        self._in_tx = False

    def in_transaction(self) -> bool:
        return self._in_tx

    @contextmanager
    def begin(self) -> Generator[None, None, None]:
        self._in_tx = True
        try:
            yield
            self.commit()
        except Exception:
            self.rollback()
            raise

    def add(self, instance: object) -> None:
        self.pending.append(instance)

    def flush(self) -> None:
        now = datetime.now(UTC)
        for item in self.pending:
            if isinstance(item, Report):
                if item.created_at is None:
                    item.created_at = now
                item.updated_at = now
                self.reports[item.id] = item
            elif isinstance(item, Prediction):
                if item.created_at is None:
                    item.created_at = now
                self.predictions[item.id] = item
        self.pending.clear()

    def commit(self) -> None:
        self.flush()
        self._in_tx = False

    def rollback(self) -> None:
        self.pending.clear()
        self._in_tx = False

    def _matches(self, row: object, clause: object) -> bool:
        if clause is None:
            return True
        if hasattr(clause, "clauses"):
            return all(self._matches(row, sub) for sub in clause.clauses)
        if isinstance(clause, BinaryExpression):
            val = getattr(row, clause.left.key)
            if type(clause.right).__name__ == "True_":
                return val is True
            return val == clause.right.value
        raise AssertionError(f"Unsupported clause: {clause!r}")

    def scalar(self, statement: Select[tuple[object]]) -> object | None:
        entity = statement.column_descriptions[0]["entity"]
        where = statement.whereclause
        if entity is User:
            return next((u for u in self.users.values() if self._matches(u, where)), None)
        if entity is Crop:
            return next((c for c in self.crops.values() if self._matches(c, where)), None)
        if entity is CropVariety:
            return next((v for v in self.varieties.values() if self._matches(v, where)), None)
        if entity is Report:
            return next((r for r in self.reports.values() if self._matches(r, where)), None)
        if entity is Prediction:
            rows = [p for p in self.predictions.values() if self._matches(p, where)]
            rows.sort(key=lambda p: (p.created_at, str(p.id)), reverse=True)
            return rows[0] if rows else None
        raise AssertionError("Unexpected query in PredictionMemorySession")


def _seed(session: PredictionMemorySession) -> dict[str, UUID]:
    tomato = Crop(id=uuid4(), code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ", is_active=True)
    banana = Crop(id=uuid4(), code="banana", name_en="Banana", name_kn="ಬಾಳೆ", is_active=True)
    for crop in (tomato, banana):
        session.crops[crop.id] = crop
    return {"tomato": tomato.id, "banana": banana.id}


def _add_user(
    session: PredictionMemorySession,
    *,
    role: str = "farmer",
    phone: str = "+919876543210",
) -> tuple[User, dict[str, str]]:
    user = User(
        id=uuid4(),
        display_name="Farmer",
        phone_number=phone,
        preferred_language="en",
        is_active=True,
    )
    assignment = RoleAssignment(id=uuid4(), user_id=user.id, role=role)
    assignment.user = user
    session.users[user.id] = user
    token = create_access_token(user.id, _TOKEN_SETTINGS)
    return user, {"Authorization": f"Bearer {token}"}


def _make_client(
    session: PredictionMemorySession,
    tmp_path: Path,
    *,
    classifier: FakeDiseaseClassifier | None = None,
    confidence_threshold: float = 0.70,
) -> tuple[TestClient, LocalImageStorage]:
    storage = LocalImageStorage(tmp_path)
    storage_settings = ImageStorageSettings(local_root=tmp_path)
    model_settings = ModelInferenceSettings(confidence_threshold=confidence_threshold)

    def override_get_db() -> Generator[Session, None, None]:
        yield session  # type: ignore[misc]

    app = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=_TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
        image_storage=storage,
        image_storage_settings=storage_settings,
        disease_classifier=classifier,
        model_inference_settings=model_settings,
    )
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), storage


def _create_report(
    client: TestClient,
    headers: dict[str, str],
    *,
    crop_id: UUID,
    submission_type: str = "disease",
    with_image: bool = True,
) -> str:
    created = client.post(
        "/api/v1/reports",
        headers=headers,
        json={"crop_id": str(crop_id), "submission_type": submission_type},
    )
    assert created.status_code == 201
    report_id = created.json()["id"]
    if with_image:
        uploaded = client.post(
            f"/api/v1/reports/{report_id}/image",
            headers=headers,
            files={"file": ("leaf.png", _valid_png(), "image/png")},
        )
        assert uploaded.status_code == 201
    return str(report_id)


def test_prediction_auth_ownership_and_missing_states(tmp_path: Path) -> None:
    session = PredictionMemorySession()
    ids = _seed(session)
    _, headers_a = _add_user(session, phone="+919876543211")
    _, headers_b = _add_user(session, phone="+919876543212")
    _, expert_headers = _add_user(session, role="expert", phone="+919876543213")
    classifier = FakeDiseaseClassifier()
    client, _ = _make_client(session, tmp_path, classifier=classifier)

    report_id = _create_report(client, headers_a, crop_id=ids["tomato"], with_image=True)

    assert client.post(f"/api/v1/reports/{report_id}/predict").status_code == 401
    assert client.get(f"/api/v1/reports/{report_id}/prediction").status_code == 401
    assert (
        client.post(f"/api/v1/reports/{report_id}/predict", headers=expert_headers).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/reports/{report_id}/prediction", headers=expert_headers).status_code
        == 403
    )

    # Cross-farmer and unknown reports return 404.
    assert client.post(f"/api/v1/reports/{report_id}/predict", headers=headers_b).status_code == 404
    assert (
        client.get(f"/api/v1/reports/{report_id}/prediction", headers=headers_b).status_code == 404
    )
    assert client.post(f"/api/v1/reports/{uuid4()}/predict", headers=headers_a).status_code == 404
    assert (
        client.get(f"/api/v1/reports/{report_id}/prediction", headers=headers_a).status_code == 404
    )


def test_prediction_rejects_missing_image_bad_crop_task_corrupt_and_unavailable_model(
    tmp_path: Path,
) -> None:
    session = PredictionMemorySession()
    ids = _seed(session)
    _, headers = _add_user(session)
    classifier = FakeDiseaseClassifier()
    client, _ = _make_client(session, tmp_path, classifier=classifier)

    no_img_id = _create_report(client, headers, crop_id=ids["tomato"], with_image=False)
    assert client.post(f"/api/v1/reports/{no_img_id}/predict", headers=headers).status_code == 422

    banana_id = _create_report(client, headers, crop_id=ids["banana"], with_image=True)
    assert client.post(f"/api/v1/reports/{banana_id}/predict", headers=headers).status_code == 422

    pest_id = _create_report(
        client, headers, crop_id=ids["tomato"], submission_type="pest", with_image=True
    )
    assert client.post(f"/api/v1/reports/{pest_id}/predict", headers=headers).status_code == 422

    # Corrupt image in private storage returns 422 instead of 500.
    corrupt_id = _create_report(client, headers, crop_id=ids["tomato"], with_image=True)
    key = session.reports[UUID(corrupt_id)].image_storage_key
    assert key is not None
    (tmp_path / key).write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
    assert client.post(f"/api/v1/reports/{corrupt_id}/predict", headers=headers).status_code == 422

    # Missing model classifier returns 503 and does not persist fake predictions.
    valid_id = _create_report(client, headers, crop_id=ids["tomato"], with_image=True)
    unavailable_client, _ = _make_client(session, tmp_path, classifier=None)
    res_503 = unavailable_client.post(f"/api/v1/reports/{valid_id}/predict", headers=headers)
    assert res_503.status_code == 503
    assert len(session.predictions) == 0


def test_prediction_persistence_retrieval_idempotency_and_versioning(tmp_path: Path) -> None:
    session = PredictionMemorySession()
    ids = _seed(session)
    _, headers = _add_user(session)

    classifier_v1 = FakeDiseaseClassifier(probabilities=[0.91, 0.06, 0.03], model_version="0.1.0")
    client_v1, _ = _make_client(session, tmp_path, classifier=classifier_v1)
    report_id = _create_report(client_v1, headers, crop_id=ids["tomato"], with_image=True)

    predicted = client_v1.post(f"/api/v1/reports/{report_id}/predict", headers=headers)
    assert predicted.status_code == 200
    body = predicted.json()
    assert body["report_id"] == report_id
    assert body["task"] == "disease"
    assert body["model_name"] == "krishinetra-disease-classifier"
    assert body["model_version"] == "0.1.0"
    assert body["status"] == "completed"
    assert body["predicted_class"] == "tomato__early_blight"
    assert body["crop_code"] == "tomato"
    assert body["disease_name"] == "early_blight"
    assert body["confidence"] == 0.91
    assert body["is_uncertain"] is False
    assert body["is_calibrated"] is False
    assert body["severity"] == {
        "status": "not_assessed",
        "level": "unknown",
        "method": None,
        "affected_area_percent": None,
        "note": body["severity"]["note"],
    }
    assert body["recommendations"]["available"] is True
    assert body["recommendations"]["guidance_level"] == "curated"
    assert "image_storage_key" not in predicted.text
    assert str(tmp_path) not in predicted.text
    assert len(session.predictions) == 1

    # Repeated predict for the same (model_name, model_version) reuses persisted prediction.
    repeat = client_v1.post(f"/api/v1/reports/{report_id}/predict", headers=headers)
    assert repeat.status_code == 200
    assert repeat.json()["id"] == body["id"]
    assert classifier_v1.predict_calls == 1
    assert len(session.predictions) == 1

    # GET retrieves the persisted prediction.
    fetched = client_v1.get(f"/api/v1/reports/{report_id}/prediction", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]

    # Backdate v1 created_at so deterministic ordering returns v2 when added under a new version.
    session.predictions[UUID(body["id"])].created_at = datetime.now(UTC) - timedelta(minutes=5)
    classifier_v2 = FakeDiseaseClassifier(probabilities=[0.50, 0.30, 0.20], model_version="0.2.0")
    client_v2, _ = _make_client(session, tmp_path, classifier=classifier_v2)
    predicted_v2 = client_v2.post(f"/api/v1/reports/{report_id}/predict", headers=headers)
    assert predicted_v2.status_code == 200
    body_v2 = predicted_v2.json()
    assert body_v2["model_version"] == "0.2.0"
    assert body_v2["predicted_class"] == "uncertain"
    assert body_v2["disease_name"] is None
    assert body_v2["top_candidate_class"] == "tomato__early_blight"
    assert body_v2["is_uncertain"] is True
    assert body_v2["recommendations"]["available"] is False
    assert body_v2["recommendations"]["guidance_level"] == "general_precautionary"
    assert len(session.predictions) == 2

    latest = client_v2.get(f"/api/v1/reports/{report_id}/prediction", headers=headers)
    assert latest.status_code == 200
    assert latest.json()["model_version"] == "0.2.0"


def test_prediction_endpoints_documented_in_openapi(tmp_path: Path) -> None:
    client, _ = _make_client(PredictionMemorySession(), tmp_path)
    spec = client.get("/openapi.json").json()
    assert "/api/v1/reports/{report_id}/predict" in spec["paths"]
    assert "/api/v1/reports/{report_id}/prediction" in spec["paths"]
    assert "503" in spec["paths"]["/api/v1/reports/{report_id}/predict"]["post"]["responses"]
