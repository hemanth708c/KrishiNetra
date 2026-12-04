from __future__ import annotations

import struct
import zlib
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import BinaryExpression, Select
from sqlalchemy.exc import OperationalError

from krishinetra_api.core.config import (
    AuthTokenSettings,
    ImageStorageSettings,
    RuntimeSecuritySettings,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.crop import Crop, CropVariety
from krishinetra_api.models.report import Report
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.storage import LocalImageStorage

_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="r" * 40)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _valid_png(width: int = 2, height: int = 2) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x00\x80\x00" * width) for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )


def _valid_jpeg(width: int = 3, height: int = 4) -> bytes:
    sof0 = b"\xff\xc0" + struct.pack(">HBHHBBBB", 11, 8, height, width, 1, 1, 0x11, 0)
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + app0 + sof0 + sos + b"\x7f\x00\xff\xd9"


def _valid_webp(width: int = 4, height: int = 4) -> bytes:
    packed = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    payload = b"\x2f" + packed.to_bytes(4, "little")
    chunk = b"VP8L" + len(payload).to_bytes(4, "little") + payload + b"\x00"
    return b"RIFF" + (4 + len(chunk)).to_bytes(4, "little") + b"WEBP" + chunk


class ReportMemorySession:
    """In-memory session fake for report API and image upload tests."""

    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.crops: dict[UUID, Crop] = {}
        self.varieties: dict[UUID, CropVariety] = {}
        self.reports: dict[UUID, Report] = {}
        self._committed_image_keys: dict[UUID, str | None] = {}
        self.pending: list[object] = []
        self._in_tx = False
        self.fail_next_flush_operational = False

    def in_transaction(self) -> bool:
        return self._in_tx

    @contextmanager
    def begin(self) -> Generator[None, None, None]:
        self._in_tx = True
        snapshot = dict(self.reports)
        try:
            yield
            self.commit()
        except Exception:
            self.reports = snapshot
            self.rollback()
            raise

    def add(self, instance: object) -> None:
        self.pending.append(instance)

    def flush(self) -> None:
        if self.fail_next_flush_operational:
            self.fail_next_flush_operational = False
            raise OperationalError("UPDATE app.reports", {}, RuntimeError("secret-db-err"))
        now = datetime.now(UTC)
        for item in self.pending:
            if isinstance(item, Report):
                if item.created_at is None:
                    item.created_at = now
                item.updated_at = now
                self.reports[item.id] = item
        for report in self.reports.values():
            report.updated_at = now
        self.pending.clear()

    def commit(self) -> None:
        for report_id, report in self.reports.items():
            self._committed_image_keys[report_id] = report.image_storage_key
        self.pending.clear()
        self._in_tx = False

    def rollback(self) -> None:
        for report_id, report in self.reports.items():
            report.image_storage_key = self._committed_image_keys.get(report_id)
        self.pending.clear()
        self._in_tx = False

    def _matches(self, row: object, clause: object) -> bool:
        if clause is None:
            return True
        if hasattr(clause, "clauses"):
            return all(self._matches(row, sub) for sub in clause.clauses)
        if isinstance(clause, BinaryExpression):
            key = clause.left.key
            val = getattr(row, key)
            if type(clause.right).__name__ == "True_":
                return val is True
            return val == clause.right.value
        raise AssertionError(f"Unsupported clause: {clause!r}")

    def scalar(self, statement: Select[tuple[object]]) -> object | None:
        entity = statement.column_descriptions[0]["entity"]
        expr = statement.column_descriptions[0]["expr"]
        where = statement.whereclause

        if entity is User:
            return next((u for u in self.users.values() if self._matches(u, where)), None)
        if entity is Crop:
            return next((c for c in self.crops.values() if self._matches(c, where)), None)
        if entity is CropVariety:
            return next((v for v in self.varieties.values() if self._matches(v, where)), None)
        if entity is Report:
            return next((r for r in self.reports.values() if self._matches(r, where)), None)
        if getattr(expr, "name", None) == "count":
            from_name = statement.get_final_froms()[0].name
            if from_name == "reports":
                return sum(1 for r in self.reports.values() if self._matches(r, where))
        raise AssertionError("Unexpected query in ReportMemorySession")

    def scalars(self, statement: Select[tuple[object]]) -> list[object]:
        entity = statement.column_descriptions[0]["entity"]
        where = statement.whereclause
        if entity is Report:
            rows = [r for r in self.reports.values() if self._matches(r, where)]
            rows.sort(
                key=lambda r: (r.submitted_at, r.created_at, str(r.id)),
                reverse=True,
            )
            offset = statement._offset or 0
            limit = statement._limit
            return rows[offset:] if limit is None else rows[offset : offset + limit]
        raise AssertionError("Unexpected scalars query in ReportMemorySession")


def _seed(session: ReportMemorySession) -> dict[str, UUID]:
    tomato = Crop(id=uuid4(), code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ", is_active=True)
    maize = Crop(id=uuid4(), code="maize", name_en="Maize", name_kn="ಮೆಕ್ಕೆಜೋಳ", is_active=True)
    inactive_crop = Crop(
        id=uuid4(), code="inactive", name_en="Old Crop", name_kn="ಹಳೆಯದು", is_active=False
    )
    for c in (tomato, maize, inactive_crop):
        session.crops[c.id] = c

    t_var = CropVariety(
        id=uuid4(),
        crop_id=tomato.id,
        code="arka",
        name_en="Arka Rakshak",
        name_kn="ಅರ್ಕಾ",
        is_active=True,
    )
    t_inactive_var = CropVariety(
        id=uuid4(),
        crop_id=tomato.id,
        code="retired",
        name_en="Retired",
        name_kn="ನಿವೃತ್ತ",
        is_active=False,
    )
    m_var = CropVariety(
        id=uuid4(),
        crop_id=maize.id,
        code="nah",
        name_en="NAH 1137",
        name_kn="ಎನ್‌ಎಎಚ್",
        is_active=True,
    )
    for v in (t_var, t_inactive_var, m_var):
        session.varieties[v.id] = v

    return {
        "tomato": tomato.id,
        "maize": maize.id,
        "inactive_crop": inactive_crop.id,
        "t_var": t_var.id,
        "t_inactive_var": t_inactive_var.id,
        "m_var": m_var.id,
    }


def _add_user(
    session: ReportMemorySession,
    *,
    role: str = "farmer",
    name: str = "Farmer",
    phone: str = "+919876543210",
) -> tuple[User, dict[str, str]]:
    user = User(
        id=uuid4(),
        display_name=name,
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
    session: ReportMemorySession,
    tmp_path: Path,
    *,
    max_upload_bytes: int = 5 * 1024 * 1024,
) -> tuple[TestClient, LocalImageStorage]:
    storage = LocalImageStorage(tmp_path)
    settings = ImageStorageSettings(local_root=tmp_path, max_upload_bytes=max_upload_bytes)

    def override_get_db() -> Generator[ReportMemorySession, None, None]:
        yield session

    app = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=_TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
        image_storage=storage,
        image_storage_settings=settings,
    )
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), storage


def test_unauthenticated_and_non_farmer_requests_are_rejected(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, expert_headers = _add_user(session, role="expert", phone="+919876543219")
    client, _ = _make_client(session, tmp_path)

    payload = {"crop_id": str(ids["tomato"]), "submission_type": "disease"}
    assert client.post("/api/v1/reports", json=payload).status_code == 401
    assert client.get("/api/v1/reports").status_code == 401
    assert client.get(f"/api/v1/reports/{uuid4()}").status_code == 401
    assert client.get(f"/api/v1/reports/{uuid4()}/image").status_code == 401

    assert client.post("/api/v1/reports", headers=expert_headers, json=payload).status_code == 403
    assert client.get("/api/v1/reports", headers=expert_headers).status_code == 403


def test_create_report_validates_crop_variety_and_derives_ownership(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    farmer, headers = _add_user(session)
    client, _ = _make_client(session, tmp_path)

    created = client.post(
        "/api/v1/reports",
        headers=headers,
        json={
            "crop_id": str(ids["tomato"]),
            "crop_variety_id": str(ids["t_var"]),
            "submission_type": "disease",
            "description": "  Yellow leaf spots observed ",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "submitted"
    assert body["submission_type"] == "disease"
    assert body["description"] == "Yellow leaf spots observed"
    assert body["has_image"] is False
    assert body["crop_code"] == "tomato"
    assert body["crop_variety_code"] == "arka"
    assert "image_storage_key" not in body
    assert "location" not in body
    assert session.reports[UUID(body["id"])].submitted_by_user_id == farmer.id

    # Invalid/inactive crop and cross-crop/inactive variety rejected.
    for bad_payload in [
        {"crop_id": str(uuid4()), "submission_type": "pest"},
        {"crop_id": str(ids["inactive_crop"]), "submission_type": "pest"},
        {
            "crop_id": str(ids["tomato"]),
            "crop_variety_id": str(ids["m_var"]),
            "submission_type": "disease",
        },
        {
            "crop_id": str(ids["tomato"]),
            "crop_variety_id": str(ids["t_inactive_var"]),
            "submission_type": "disease",
        },
        {
            "crop_id": str(ids["tomato"]),
            "submission_type": "disease",
            "submitted_by_user_id": str(uuid4()),
        },
        {
            "crop_id": str(ids["tomato"]),
            "submission_type": "disease",
            "location": "POINT(77.5 12.9)",
        },
        {
            "crop_id": str(ids["tomato"]),
            "submission_type": "disease",
            "status": "resolved",
        },
    ]:
        assert client.post("/api/v1/reports", headers=headers, json=bad_payload).status_code == 422


def test_report_listing_ordering_pagination_and_cross_farmer_isolation(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, headers_a = _add_user(session, name="Farmer A", phone="+919876543211")
    _, headers_b = _add_user(session, name="Farmer B", phone="+919876543212")
    client, _ = _make_client(session, tmp_path)

    r1 = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"crop_id": str(ids["tomato"]), "submission_type": "disease"},
    ).json()
    r2 = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"crop_id": str(ids["maize"]), "submission_type": "pest"},
    ).json()
    # Adjust submitted_at deterministically to verify newest-first ordering.
    session.reports[UUID(r1["id"])].submitted_at = datetime.now(UTC) - timedelta(minutes=5)
    session.reports[UUID(r2["id"])].submitted_at = datetime.now(UTC)

    rb = client.post(
        "/api/v1/reports",
        headers=headers_b,
        json={"crop_id": str(ids["tomato"]), "submission_type": "pest"},
    ).json()

    list_a = client.get("/api/v1/reports", headers=headers_a, params={"limit": 1, "offset": 0})
    assert list_a.status_code == 200
    assert list_a.json()["total"] == 2
    assert [item["id"] for item in list_a.json()["items"]] == [r2["id"]]

    list_a_page2 = client.get(
        "/api/v1/reports", headers=headers_a, params={"limit": 1, "offset": 1}
    )
    assert [item["id"] for item in list_a_page2.json()["items"]] == [r1["id"]]

    # Cross-farmer access returns 404 (no enumeration) and unknown returns 404.
    assert client.get(f"/api/v1/reports/{rb['id']}", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/reports/{uuid4()}", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/reports/{r1['id']}", headers=headers_b).status_code == 404


def test_secure_image_upload_retrieval_and_ownership(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, headers_a = _add_user(session, name="Farmer A", phone="+919876543211")
    _, headers_b = _add_user(session, name="Farmer B", phone="+919876543212")
    client, _ = _make_client(session, tmp_path)

    report_id = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"crop_id": str(ids["tomato"]), "submission_type": "disease"},
    ).json()["id"]

    # Image does not exist before upload.
    assert client.get(f"/api/v1/reports/{report_id}/image", headers=headers_a).status_code == 404

    png_bytes = _valid_png(2, 2)
    uploaded = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers_a,
        files={"file": ("leaf_photo.png", png_bytes, "image/png")},
    )
    assert uploaded.status_code == 201
    upload_body = uploaded.json()
    assert upload_body == {
        "report_id": report_id,
        "has_image": True,
        "content_type": "image/png",
        "size_bytes": len(png_bytes),
        "width": 2,
        "height": 2,
    }

    stored_key = session.reports[UUID(report_id)].image_storage_key
    assert stored_key is not None
    assert "leaf_photo" not in stored_key
    assert stored_key.startswith(f"reports/{report_id}/")
    assert (tmp_path / stored_key).read_bytes() == png_bytes

    # Duplicate upload cannot overwrite existing image.
    duplicate = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers_a,
        files={"file": ("second.jpg", _valid_jpeg(), "image/jpeg")},
    )
    assert duplicate.status_code == 409
    assert (tmp_path / stored_key).read_bytes() == png_bytes

    # Owner retrieves exact bytes with safe headers.
    fetched = client.get(f"/api/v1/reports/{report_id}/image", headers=headers_a)
    assert fetched.status_code == 200
    assert fetched.content == png_bytes
    assert fetched.headers["content-type"] == "image/png"
    assert fetched.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in fetched.headers["cache-control"]

    # Other farmer cannot upload or retrieve image.
    assert client.get(f"/api/v1/reports/{report_id}/image", headers=headers_b).status_code == 404
    assert (
        client.post(
            f"/api/v1/reports/{report_id}/image",
            headers=headers_b,
            files={"file": ("hijack.png", png_bytes, "image/png")},
        ).status_code
        == 404
    )


def test_direct_binary_jpeg_and_webp_upload_validation(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, headers = _add_user(session)
    client, _ = _make_client(session, tmp_path)

    for raw_bytes, mime in [(_valid_jpeg(3, 4), "image/jpeg"), (_valid_webp(4, 4), "image/webp")]:
        report_id = client.post(
            "/api/v1/reports",
            headers=headers,
            json={"crop_id": str(ids["maize"]), "submission_type": "pest"},
        ).json()["id"]
        res = client.post(
            f"/api/v1/reports/{report_id}/image",
            headers={**headers, "Content-Type": mime},
            content=raw_bytes,
        )
        assert res.status_code == 201
        assert res.json()["content_type"] == mime


def test_image_upload_rejects_bad_content_oversize_and_path_traversal(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, headers = _add_user(session)
    png_bytes = _valid_png(2, 2)
    client, _ = _make_client(session, tmp_path, max_upload_bytes=len(png_bytes))

    report_id = client.post(
        "/api/v1/reports",
        headers=headers,
        json={"crop_id": str(ids["tomato"]), "submission_type": "disease"},
    ).json()["id"]

    # Path traversal in filename rejected.
    traversal = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers,
        files={"file": ("../../evil.png", png_bytes, "image/png")},
    )
    assert traversal.status_code == 422

    # MIME/content mismatch rejected.
    mismatch = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers,
        files={"file": ("fake.jpg", png_bytes, "image/jpeg")},
    )
    assert mismatch.status_code == 422

    # Corrupt image rejected.
    corrupt = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers,
        files={"file": ("bad.png", b"\x89PNG\r\n\x1a\ncorrupt", "image/png")},
    )
    assert corrupt.status_code == 422

    # Unsupported MIME rejected.
    unsupported = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers,
        files={"file": ("doc.pdf", b"%PDF-1.7", "application/pdf")},
    )
    assert unsupported.status_code == 415

    # Oversized upload rejected (strictly larger than max_upload_bytes).
    bigger_png = _valid_png(12, 12)
    oversize = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers={**headers, "Content-Type": "image/png"},
        content=bigger_png,
    )
    assert oversize.status_code == 413
    assert list(tmp_path.rglob("*")) == []


def test_db_failure_during_image_attach_cleans_up_orphaned_file(tmp_path: Path) -> None:
    session = ReportMemorySession()
    ids = _seed(session)
    _, headers = _add_user(session)
    client, _ = _make_client(session, tmp_path)

    report_id = client.post(
        "/api/v1/reports",
        headers=headers,
        json={"crop_id": str(ids["tomato"]), "submission_type": "disease"},
    ).json()["id"]

    session.fail_next_flush_operational = True
    response = client.post(
        f"/api/v1/reports/{report_id}/image",
        headers=headers,
        files={"file": ("leaf.png", _valid_png(), "image/png")},
    )
    assert response.status_code == 503
    assert "secret-db-err" not in response.text
    assert session.reports[UUID(report_id)].image_storage_key is None
    # Verify no orphaned files remain under storage root.
    files_remaining = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files_remaining == []


def test_report_endpoints_documented_in_openapi(tmp_path: Path) -> None:
    client, _ = _make_client(ReportMemorySession(), tmp_path)
    spec = client.get("/openapi.json").json()
    assert "/api/v1/reports" in spec["paths"]
    assert "/api/v1/reports/{report_id}" in spec["paths"]
    assert "/api/v1/reports/{report_id}/image" in spec["paths"]
    assert "413" in spec["paths"]["/api/v1/reports/{report_id}/image"]["post"]["responses"]
    assert "415" in spec["paths"]["/api/v1/reports/{report_id}/image"]["post"]["responses"]
