"""Unit and API tests for verified farm coordinates and weather lookup integration."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import (
    FarmerLocationUpdateRequest,
    FarmerProfileCreateRequest,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.user import User
from krishinetra_api.services.location import (
    LocationUnavailableError,
    resolve_farmer_weather_location,
)
from krishinetra_api.services.weather import (
    CurrentWeatherData,
    DailyForecastItem,
    ForecastWeatherData,
)


class _InMemoryFarmSession:
    def __init__(self, profiles: dict[object, FarmerProfile]) -> None:
        self._profiles = profiles
        self._in_tx = False

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _InMemoryFarmSession:
        self._in_tx = True
        return self

    def __enter__(self) -> _InMemoryFarmSession:
        return self

    def __exit__(self, *_args: object) -> None:
        self._in_tx = False

    def scalar(self, statement: object) -> FarmerProfile | None:
        sql_text = str(statement)
        if "farmer_profiles" in sql_text:
            params = statement.compile().params  # type: ignore[attr-defined]
            for val in params.values():
                if val in self._profiles:
                    return self._profiles[val]
        return None

    def add(self, obj: FarmerProfile) -> None:
        self._profiles[obj.user_id] = obj

    def flush(self) -> None:
        now = datetime.now(UTC)
        for profile in self._profiles.values():
            if profile.created_at is None:
                profile.created_at = now
            profile.updated_at = now


class _StubWeatherService:
    def __init__(self) -> None:
        self.requested_coords: list[tuple[float, float]] = []

    async def get_current_weather(self, *, latitude: float, longitude: float) -> CurrentWeatherData:
        self.requested_coords.append((latitude, longitude))
        return CurrentWeatherData(
            provider="open-meteo",
            data_kind="current_observation",
            observed_at="2026-12-05T08:00",
            timezone="Asia/Kolkata",
            timezone_abbreviation="IST",
            temperature_c=27.5,
            relative_humidity_percent=64.0,
            precipitation_mm=0.0,
            wind_speed_kmh=9.4,
            weather_code=1,
            weather_condition="Mainly clear",
            cache_hit=False,
            fetched_at=datetime.now(UTC),
        )

    async def get_forecast(self, *, latitude: float, longitude: float) -> ForecastWeatherData:
        self.requested_coords.append((latitude, longitude))
        return ForecastWeatherData(
            provider="open-meteo",
            data_kind="forecast",
            issued_at=datetime.now(UTC),
            timezone="Asia/Kolkata",
            timezone_abbreviation="IST",
            days=[
                DailyForecastItem(
                    forecast_date=date(2026, 12, 5),
                    temperature_max_c=29.0,
                    temperature_min_c=19.0,
                    precipitation_sum_mm=1.2,
                    relative_humidity_mean_percent=66.0,
                    weather_code=2,
                    weather_condition="Partly cloudy",
                )
            ],
            cache_hit=False,
            fetched_at=datetime.now(UTC),
        )


def test_farm_coordinate_schema_validation() -> None:
    valid = FarmerLocationUpdateRequest(latitude=12.9716, longitude=77.5946)
    assert valid.latitude == 12.9716
    assert valid.longitude == 77.5946

    for bad_lat, bad_lon in [(-90.1, 77.0), (90.1, 77.0), (12.0, -180.1), (12.0, 180.1)]:
        with pytest.raises(ValueError):
            FarmerLocationUpdateRequest(latitude=bad_lat, longitude=bad_lon)

    with pytest.raises(ValueError):
        FarmerLocationUpdateRequest(latitude=float("nan"), longitude=77.0)

    with pytest.raises(ValueError, match="together"):
        FarmerProfileCreateRequest(farm_latitude=12.97)


def test_save_update_and_weather_with_verified_farm_location() -> None:
    user_a = User(
        id=uuid4(),
        display_name="Farmer A",
        phone_number="+919900000001",
        preferred_language="en",
    )
    user_b = User(
        id=uuid4(),
        display_name="Farmer B",
        phone_number="+919900000002",
        preferred_language="en",
    )
    profiles: dict[object, FarmerProfile] = {}
    session = _InMemoryFarmSession(profiles)
    weather_stub = _StubWeatherService()

    active_user = SimpleNamespace(current=user_a)
    app = create_app(lambda: None, weather_service=weather_stub)
    app.dependency_overrides[require_farmer] = lambda: active_user.current
    app.dependency_overrides[get_db] = lambda: session
    client = TestClient(app)

    # Missing location returns 422 without guessing coordinates.
    missing_res = client.get("/api/v1/weather/current")
    assert missing_res.status_code == 422
    assert weather_stub.requested_coords == []

    # Invalid coordinates rejected with 422.
    bad_res = client.put("/api/v1/farmers/me/location", json={"latitude": 95.0, "longitude": 77.5})
    assert bad_res.status_code == 422

    # Save verified farm location for Farmer A.
    save_res = client.put(
        "/api/v1/farmers/me/location",
        json={"latitude": 12.9716, "longitude": 77.5946},
    )
    assert save_res.status_code == 200
    assert save_res.json()["farm_latitude"] == 12.9716
    assert save_res.json()["farm_longitude"] == 77.5946

    # Weather endpoints now succeed using Farmer A's verified farm coordinates.
    cur_res = client.get("/api/v1/weather/current")
    fc_res = client.get("/api/v1/weather/forecast")
    assert cur_res.status_code == 200
    assert fc_res.status_code == 200
    assert cur_res.json()["location_source"] == "verified_farm_location"
    assert fc_res.json()["days"][0]["temperature_max_c"] == 29.0
    assert weather_stub.requested_coords == [(12.9716, 77.5946), (12.9716, 77.5946)]

    # Farmer A can update saved location.
    upd_res = client.put(
        "/api/v1/farmers/me/location",
        json={"latitude": 13.0827, "longitude": 80.2707},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["farm_latitude"] == 13.0827

    # Farmer B has no location and cannot inherit Farmer A's coordinates.
    active_user.current = user_b
    b_res = client.get("/api/v1/weather/current")
    assert b_res.status_code == 422

    with pytest.raises(LocationUnavailableError):
        resolve_farmer_weather_location(session, user_id=user_b.id)
