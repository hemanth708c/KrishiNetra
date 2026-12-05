"""API tests for Phase 7 weather, geospatial intelligence, and insights endpoints."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
from sqlalchemy import BinaryExpression, Select
from sqlalchemy.orm import Session

import krishinetra_api.api.routes.geospatial as geospatial_routes
import krishinetra_api.services.insights as insights_service
from krishinetra_api.core.config import AuthTokenSettings, RuntimeSecuritySettings, WeatherSettings
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.crop import Crop
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token
from krishinetra_api.services.geospatial import (
    CropFrequencyItem,
    DistrictDiseaseAggregate,
    GeospatialHotspotsResult,
    GeospatialSummaryResult,
    PredictionClassFrequencyItem,
    SpatialHotspotCluster,
)
from krishinetra_api.services.weather import OpenMeteoWeatherService

_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="w" * 40)


class Phase7MemorySession:
    """Minimal in-memory session for Phase 7 weather and insights API tests."""

    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.profiles: dict[UUID, FarmerProfile] = {}
        self.crops: dict[UUID, Crop] = {}
        self.reports: dict[UUID, Report] = {}
        self.predictions: dict[UUID, Prediction] = {}

    def _matches(self, row: object, clause: object) -> bool:
        if clause is None:
            return True
        if hasattr(clause, "clauses"):
            return all(self._matches(row, sub) for sub in clause.clauses)
        if isinstance(clause, BinaryExpression):
            val = getattr(row, clause.left.key)
            op_name = getattr(clause.operator, "__name__", "")
            if op_name == "is_not" and type(clause.right).__name__ == "Null":
                return val is not None
            if op_name == "in_op":
                return val in clause.right.value
            return val == clause.right.value
        raise AssertionError(f"Unsupported clause: {clause!r}")

    def scalar(self, statement: Select[tuple[object]]) -> object | None:
        entity = statement.column_descriptions[0]["entity"]
        where = statement.whereclause
        if entity is User:
            return next((u for u in self.users.values() if self._matches(u, where)), None)
        if entity is FarmerProfile:
            return next((p for p in self.profiles.values() if self._matches(p, where)), None)
        if entity is Report:
            rows = [r for r in self.reports.values() if self._matches(r, where)]
            rows.sort(key=lambda r: (r.submitted_at, r.created_at, str(r.id)), reverse=True)
            return rows[0] if rows else None
        raise AssertionError(f"Unexpected scalar query: {entity}")

    def scalars(self, statement: Select[tuple[object]]) -> list[object]:
        entity = statement.column_descriptions[0]["entity"]
        where = statement.whereclause
        if entity is Report:
            rows = [r for r in self.reports.values() if self._matches(r, where)]
            rows.sort(key=lambda r: (r.submitted_at, r.created_at, str(r.id)), reverse=True)
            return rows[:5]
        if entity is Prediction:
            rows = [p for p in self.predictions.values() if self._matches(p, where)]
            rows.sort(key=lambda p: (p.created_at, str(p.id)), reverse=True)
            return rows[:5]
        raise AssertionError(f"Unexpected scalars query: {entity}")


def _add_user(
    session: Phase7MemorySession,
    *,
    role: str = "farmer",
    district: str | None = None,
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
    if district is not None:
        profile = FarmerProfile(
            id=uuid4(),
            user_id=user.id,
            farm_name="Test Farm",
            village="Sample Village",
            taluk="Sample Taluk",
            district=district,
            state="Karnataka",
        )
        session.profiles[profile.id] = profile
    token = create_access_token(user.id, _TOKEN_SETTINGS)
    return user, {"Authorization": f"Bearer {token}"}


def _mock_weather_service(*, fail_mode: str | None = None) -> OpenMeteoWeatherService:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if fail_mode == "timeout":
            raise httpx2.ReadTimeout("timeout", request=request)
        if fail_mode == "malformed":
            return httpx2.Response(200, json={"unexpected": "shape"})
        if "daily" in str(request.url):
            return httpx2.Response(
                200,
                json={
                    "timezone": "Asia/Kolkata",
                    "timezone_abbreviation": "IST",
                    "daily": {
                        "time": [f"2026-12-0{i}" for i in range(4, 10)] + ["2026-12-10"],
                        "weather_code": [61, 63, 2, 1, 0, 3, 80],
                        "temperature_2m_max": [23.0, 22.5, 25.0, 26.0, 27.0, 26.0, 24.0],
                        "temperature_2m_min": [15.0, 15.0, 16.0, 16.5, 17.0, 16.0, 15.5],
                        "precipitation_sum": [2.0, 5.0, 0.0, 0.0, 0.0, 0.5, 3.0],
                        "relative_humidity_2m_mean": [88, 90, 74, 70, 68, 75, 85],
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
                    "wind_speed_10m": 10.5,
                    "weather_code": 61,
                },
            },
        )

    return OpenMeteoWeatherService(
        WeatherSettings(current_cache_ttl_seconds=600, forecast_cache_ttl_seconds=1800),
        transport=httpx2.MockTransport(handler),
    )


def _make_client(
    session: Phase7MemorySession,
    *,
    weather_service: OpenMeteoWeatherService | None = None,
) -> TestClient:
    def override_get_db() -> Generator[Session, None, None]:
        yield session  # type: ignore[misc]

    app = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=_TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
        weather_service=weather_service or _mock_weather_service(),
    )
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_weather_endpoints_auth_location_privacy_and_errors() -> None:
    session = Phase7MemorySession()
    farmer_a, headers_a = _add_user(session, district="Bengaluru Rural", phone="+919876543211")
    farmer_b, headers_b = _add_user(session, district="Mandya", phone="+919876543212")
    _, expert_headers = _add_user(session, role="expert", phone="+919876543213")
    tomato = Crop(id=uuid4(), code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ", is_active=True)

    client = _make_client(session)

    # Auth and role enforcement.
    assert client.get("/api/v1/weather/current").status_code == 401
    assert client.get("/api/v1/weather/forecast").status_code == 401
    assert client.get("/api/v1/weather/current", headers=expert_headers).status_code == 403
    assert client.get("/api/v1/weather/forecast", headers=expert_headers).status_code == 403

    # Missing coordinates returns 422 even when district/village profile exists.
    missing_loc = client.get("/api/v1/weather/current", headers=headers_a)
    assert missing_loc.status_code == 422
    assert "never geocoded" in missing_loc.json()["detail"]

    # Add an owned report with verified PostGIS coordinates.
    now = datetime.now(UTC)
    report_a = Report(
        id=uuid4(),
        submitted_by_user_id=farmer_a.id,
        crop_id=tomato.id,
        submission_type="disease",
        status="submitted",
        location=WKTElement("POINT(77.5946 12.9716)", srid=4326),
        submitted_at=now,
        created_at=now,
        updated_at=now,
    )
    report_a.crop = tomato
    session.reports[report_a.id] = report_a

    # Cross-farmer report_id returns 404.
    assert (
        client.get(
            "/api/v1/weather/current",
            headers=headers_b,
            params={"report_id": str(report_a.id)},
        ).status_code
        == 404
    )

    cur = client.get(
        "/api/v1/weather/current",
        headers=headers_a,
        params={"report_id": str(report_a.id)},
    )
    assert cur.status_code == 200
    cur_body = cur.json()
    assert cur_body["provider"] == "open-meteo"
    assert cur_body["data_kind"] == "current_observation"
    assert cur_body["location_source"] == "report_location"
    assert cur_body["district"] == "Bengaluru Rural"
    assert cur_body["temperature_c"] == 20.5
    assert "12.9716" not in cur.text
    assert "77.5946" not in cur.text

    fc = client.get("/api/v1/weather/forecast", headers=headers_a)
    assert fc.status_code == 200
    assert fc.json()["data_kind"] == "forecast"
    assert len(fc.json()["days"]) == 7
    assert "12.9716" not in fc.text
    assert "77.5946" not in fc.text

    # Provider failure -> 503, malformed provider -> 502.
    assert (
        _make_client(session, weather_service=_mock_weather_service(fail_mode="timeout"))
        .get("/api/v1/weather/current", headers=headers_a)
        .status_code
        == 503
    )
    assert (
        _make_client(session, weather_service=_mock_weather_service(fail_mode="malformed"))
        .get("/api/v1/weather/current", headers=headers_a)
        .status_code
        == 502
    )
    assert farmer_b.id != farmer_a.id


def test_geospatial_and_insights_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    session = Phase7MemorySession()
    farmer, headers = _add_user(session, district="Bengaluru Rural", phone="+919876543211")
    _, expert_headers = _add_user(session, role="expert", phone="+919876543213")
    tomato = Crop(id=uuid4(), code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ", is_active=True)

    now = datetime.now(UTC)
    report = Report(
        id=uuid4(),
        submitted_by_user_id=farmer.id,
        crop_id=tomato.id,
        submission_type="disease",
        status="submitted",
        location=WKTElement("POINT(77.5946 12.9716)", srid=4326),
        submitted_at=now,
        created_at=now,
        updated_at=now,
    )
    report.crop = tomato
    session.reports[report.id] = report

    pred = Prediction(
        id=uuid4(),
        report_id=report.id,
        task="disease",
        model_name="krishinetra-disease-classifier",
        model_version="0.1.0",
        status="completed",
        class_label="tomato__late_blight",
        confidence=Decimal("0.8700"),
        result_payload={},
        created_at=now,
    )
    session.predictions[pred.id] = pred

    summary_result = GeospatialSummaryResult(
        status="available",
        window_days=30,
        window_start=now - timedelta(days=30),
        window_end=now,
        total_reports_current_window=8,
        total_reports_previous_window=3,
        reports_with_spatial_location=6,
        district_summaries=(
            DistrictDiseaseAggregate(
                district="Bengaluru Rural",
                state="Karnataka",
                crop_code="tomato",
                crop_name_en="Tomato",
                submission_type="disease",
                report_count=8,
            ),
        ),
        crop_frequencies=(
            CropFrequencyItem(crop_code="tomato", crop_name_en="Tomato", report_count=8),
        ),
        persisted_prediction_frequencies=(
            PredictionClassFrequencyItem(class_label="tomato__late_blight", prediction_count=2),
        ),
        note="Privacy-preserving district summary.",
    )
    hotspots_result = GeospatialHotspotsResult(
        status="available",
        method="postgis_st_snaptogrid",
        window_days=30,
        min_report_threshold=5,
        min_distinct_farmers=2,
        grid_resolution_degrees=0.25,
        total_spatial_reports=6,
        hotspots=(
            SpatialHotspotCluster(
                grid_cell_id="cell_13.00_77.50",
                grid_resolution_degrees=0.25,
                region_district="Bengaluru Rural",
                region_state="Karnataka",
                report_count=6,
                distinct_farmer_count=3,
                classification="reported_disease_activity",
            ),
        ),
        note="Reported disease activity, not a confirmed outbreak.",
    )

    monkeypatch.setattr(
        geospatial_routes,
        "get_disease_intelligence_summary",
        lambda *args, **kwargs: summary_result,
    )
    monkeypatch.setattr(
        insights_service,
        "get_disease_intelligence_summary",
        lambda *args, **kwargs: summary_result,
    )
    monkeypatch.setattr(
        geospatial_routes,
        "get_spatial_disease_hotspots",
        lambda *args, **kwargs: hotspots_result,
    )

    client = _make_client(session)

    assert client.get("/api/v1/geospatial/summary").status_code == 401
    assert client.get("/api/v1/geospatial/hotspots", headers=expert_headers).status_code == 403
    assert client.get("/api/v1/insights/me", headers=expert_headers).status_code == 403

    summary_res = client.get("/api/v1/geospatial/summary", headers=headers, params={"days": 30})
    assert summary_res.status_code == 200
    assert summary_res.json()["total_reports_current_window"] == 8
    assert summary_res.json()["persisted_prediction_frequencies"][0]["prediction_count"] == 2

    hotspots_res = client.get("/api/v1/geospatial/hotspots", headers=headers)
    assert hotspots_res.status_code == 200
    assert hotspots_res.json()["hotspots"][0]["classification"] == "reported_disease_activity"
    assert hotspots_res.json()["hotspots"][0]["grid_cell_id"] == "cell_13.00_77.50"

    insights_res = client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "tomato", "disease_name": "late_blight"},
    )
    assert insights_res.status_code == 200
    body = insights_res.json()
    assert body["weather_status"] == "available"
    assert body["current_weather"]["temperature_c"] == 20.5
    assert len(body["farmer_reports"]) == 1
    assert len(body["persisted_predictions"]) == 1
    assert body["environmental_risk_assessments"][0]["risk_level"] == "high"
    assert body["environmental_risk_assessments"][0]["is_environmental_suitability_only"] is True
    assert "12.9716" not in insights_res.text
    assert "77.5946" not in insights_res.text

    # Newly added rule via API
    # Newly added rules via API: grape/black_rot is supported; grape/esca_black_measles is not
    grape_black_rot_res = client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "grape", "disease_name": "black_rot"},
    )
    assert grape_black_rot_res.status_code == 200
    grape_br_assessment = grape_black_rot_res.json()["environmental_risk_assessments"][0]
    assert grape_br_assessment["rule_available"] is True
    # Mock weather uses 20.5 C, 88% RH, and rain -> moderate for grape/black_rot
    assert grape_br_assessment["risk_level"] == "moderate"

    grape_esca_res = client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "grape", "disease_name": "esca_black_measles"},
    )
    assert grape_esca_res.status_code == 200
    grape_esca_assessment = grape_esca_res.json()["environmental_risk_assessments"][0]
    assert grape_esca_assessment["rule_available"] is False
    assert grape_esca_assessment["risk_level"] == "unknown"

    apple_res = client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "apple", "disease_name": "apple_scab"},
    )
    assert apple_res.status_code == 200
    assert apple_res.json()["environmental_risk_assessments"][0]["rule_available"] is True
    # Mock weather uses 20.5 C and 88% RH -> moderate for apple_scab (high >= 90% RH)
    assert apple_res.json()["environmental_risk_assessments"][0]["risk_level"] == "moderate"

    # Unsupported disease via API remains unknown/unavailable
    unsupported_res = client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "orange", "disease_name": "huanglongbing_citrus_greening"},
    )
    assert unsupported_res.status_code == 200
    assert unsupported_res.json()["environmental_risk_assessments"][0]["rule_available"] is False
    assert unsupported_res.json()["environmental_risk_assessments"][0]["risk_level"] == "unknown"

    # Missing coordinates yields location_unavailable + unknown risk
    _, farmer_no_loc_headers = _add_user(session, phone="+919876543214")
    no_loc_res = client.get(
        "/api/v1/insights/me",
        headers=farmer_no_loc_headers,
        params={"crop_code": "potato", "disease_name": "late_blight"},
    )
    assert no_loc_res.status_code == 200
    assert no_loc_res.json()["weather_status"] == "location_unavailable"
    assert no_loc_res.json()["environmental_risk_assessments"][0]["risk_level"] == "unknown"

    # Weather provider failure yields provider_unavailable + unknown risk
    failing_client = _make_client(
        session,
        weather_service=_mock_weather_service(fail_mode="timeout"),
    )
    prov_err_res = failing_client.get(
        "/api/v1/insights/me",
        headers=headers,
        params={"crop_code": "squash", "disease_name": "powdery_mildew"},
    )
    assert prov_err_res.status_code == 200
    assert prov_err_res.json()["weather_status"] == "provider_unavailable"
    assert prov_err_res.json()["environmental_risk_assessments"][0]["risk_level"] == "unknown"

    spec = client.get("/openapi.json").json()
    for path in (
        "/api/v1/weather/current",
        "/api/v1/weather/forecast",
        "/api/v1/geospatial/summary",
        "/api/v1/geospatial/hotspots",
        "/api/v1/insights/me",
    ):
        assert path in spec["paths"]
