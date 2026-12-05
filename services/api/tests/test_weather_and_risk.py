"""Unit tests for Phase 7 weather client, location resolution, and risk rules."""

from __future__ import annotations

import json
import struct
from datetime import date
from uuid import uuid4

import anyio
import httpx2
import pytest
from geoalchemy2.elements import WKBElement, WKTElement

from krishinetra_api.core.config import WeatherSettings
from krishinetra_api.services.location import (
    LocationUnavailableError,
    extract_point_coordinates,
)
from krishinetra_api.services.risk_assessment import (
    ENVIRONMENTAL_RISK_DISCLAIMER,
    assess_weather_disease_risk,
)
from krishinetra_api.services.risk_rules import (
    ENVIRONMENTAL_RISK_RULES,
    UNSUPPORTED_DISEASE_REASONS,
    get_supported_crop_diseases,
)
from krishinetra_api.services.weather import (
    InvalidCoordinatesError,
    OpenMeteoWeatherService,
    WeatherProviderResponseError,
    WeatherProviderUnavailableError,
    validate_coordinates,
)


def _current_payload() -> dict[str, object]:
    return {
        "latitude": 12.97,
        "longitude": 77.59,
        "timezone": "Asia/Kolkata",
        "timezone_abbreviation": "IST",
        "current": {
            "time": "2026-12-04T16:00",
            "temperature_2m": 21.5,
            "relative_humidity_2m": 88,
            "precipitation": 2.4,
            "wind_speed_10m": 11.2,
            "weather_code": 61,
        },
    }


def _forecast_payload() -> dict[str, object]:
    return {
        "latitude": 12.97,
        "longitude": 77.59,
        "timezone": "Asia/Kolkata",
        "timezone_abbreviation": "IST",
        "daily": {
            "time": [f"2026-12-0{i}" for i in range(4, 10)] + ["2026-12-10"],
            "weather_code": [61, 63, 2, 1, 0, 3, 80],
            "temperature_2m_max": [24.0, 23.5, 26.0, 27.1, 28.0, 26.5, 25.0],
            "temperature_2m_min": [16.0, 15.5, 16.2, 17.0, 17.4, 16.8, 16.1],
            "precipitation_sum": [3.2, 8.5, 0.0, 0.0, 0.0, 0.4, 4.1],
            "relative_humidity_2m_mean": [86, 90, 74, 68, 65, 76, 84],
        },
    }


def test_weather_current_and_forecast_parsing_and_caching() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if "daily" in str(request.url):
            return httpx2.Response(200, json=_forecast_payload())
        return httpx2.Response(200, json=_current_payload())

    service = OpenMeteoWeatherService(
        WeatherSettings(current_cache_ttl_seconds=600, forecast_cache_ttl_seconds=1800),
        transport=httpx2.MockTransport(handler),
    )

    async def _run() -> None:
        first_cur = await service.get_current_weather(latitude=12.9716, longitude=77.5946)
        second_cur = await service.get_current_weather(latitude=12.9716, longitude=77.5946)
        assert first_cur.provider == "open-meteo"
        assert first_cur.data_kind == "current_observation"
        assert first_cur.timezone == "Asia/Kolkata"
        assert first_cur.temperature_c == 21.5
        assert first_cur.relative_humidity_percent == 88.0
        assert first_cur.precipitation_mm == 2.4
        assert first_cur.wind_speed_kmh == 11.2
        assert first_cur.weather_condition == "Slight rain"
        assert first_cur.cache_hit is False
        assert second_cur.cache_hit is True

        first_fc = await service.get_forecast(latitude=12.9716, longitude=77.5946)
        second_fc = await service.get_forecast(latitude=12.9716, longitude=77.5946)
        assert first_fc.data_kind == "forecast"
        assert len(first_fc.days) == 7
        assert first_fc.days[0].forecast_date == date(2026, 12, 4)
        assert first_fc.days[0].temperature_max_c == 24.0
        assert first_fc.days[0].relative_humidity_mean_percent == 86.0
        assert first_fc.cache_hit is False
        assert second_fc.cache_hit is True
        assert calls == 2

    anyio.run(_run)


def test_weather_handles_invalid_coordinates_timeouts_and_malformed_responses() -> None:
    with pytest.raises(InvalidCoordinatesError):
        validate_coordinates(91.0, 77.5)
    with pytest.raises(InvalidCoordinatesError):
        validate_coordinates(12.9, -181.0)
    with pytest.raises(InvalidCoordinatesError):
        validate_coordinates(float("nan"), 77.5)

    def timeout_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timed out", request=request)

    timeout_svc = OpenMeteoWeatherService(transport=httpx2.MockTransport(timeout_handler))
    with pytest.raises(WeatherProviderUnavailableError):
        anyio.run(lambda: timeout_svc.get_current_weather(latitude=12.97, longitude=77.59))

    def bad_json_handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"{not-json")

    bad_json_svc = OpenMeteoWeatherService(transport=httpx2.MockTransport(bad_json_handler))
    with pytest.raises(WeatherProviderResponseError):
        anyio.run(lambda: bad_json_svc.get_current_weather(latitude=12.97, longitude=77.59))

    def mismatch_handler(_: httpx2.Request) -> httpx2.Response:
        payload = _forecast_payload()
        payload["daily"]["temperature_2m_max"] = [24.0]  # type: ignore[index]
        return httpx2.Response(200, text=json.dumps(payload))

    mismatch_svc = OpenMeteoWeatherService(transport=httpx2.MockTransport(mismatch_handler))
    with pytest.raises(WeatherProviderResponseError):
        anyio.run(lambda: mismatch_svc.get_forecast(latitude=12.97, longitude=77.59))

    def upstream_503(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503, json={"error": True})

    svc_503 = OpenMeteoWeatherService(transport=httpx2.MockTransport(upstream_503))
    with pytest.raises(WeatherProviderUnavailableError):
        anyio.run(lambda: svc_503.get_current_weather(latitude=12.97, longitude=77.59))


def test_extract_point_coordinates_supports_wkt_and_ewkb() -> None:
    assert extract_point_coordinates(WKTElement("POINT(77.5946 12.9716)", srid=4326)) == (
        12.9716,
        77.5946,
    )
    assert extract_point_coordinates("SRID=4326;POINT(76.6394 12.2958)") == (12.2958, 76.6394)
    ewkb = struct.pack("<BII2d", 1, 0x20000001, 4326, 77.5, 13.0)
    assert extract_point_coordinates(WKBElement(ewkb, srid=4326)) == (13.0, 77.5)
    assert extract_point_coordinates(None) is None
    assert LocationUnavailableError.__name__ == "LocationUnavailableError"
    assert uuid4() != uuid4()


def test_weather_disease_risk_rules_and_suitability_distinction() -> None:
    high = assess_weather_disease_risk(
        crop_code="tomato",
        disease_name="late_blight",
        temperature_c=19.0,
        relative_humidity_percent=90.0,
        precipitation_mm=2.5,
    )
    assert high.risk_level == "high"
    assert high.rule_available is True
    assert high.is_environmental_suitability_only is True
    assert high.disclaimer == ENVIRONMENTAL_RISK_DISCLAIMER
    assert high.rule_source is not None
    assert len(high.contributing_factors) >= 2

    low = assess_weather_disease_risk(
        crop_code="tomato",
        disease_name="late_blight",
        temperature_c=35.0,
        relative_humidity_percent=40.0,
        precipitation_mm=0.0,
    )
    assert low.risk_level == "low"

    missing_weather = assess_weather_disease_risk(
        crop_code="tomato",
        disease_name="late_blight",
        temperature_c=None,
        relative_humidity_percent=None,
        precipitation_mm=None,
    )
    assert missing_weather.risk_level == "unknown"
    assert missing_weather.rule_available is True

    unsupported = assess_weather_disease_risk(
        crop_code="banana",
        disease_name="panama_wilt",
        temperature_c=25.0,
        relative_humidity_percent=85.0,
        precipitation_mm=1.0,
    )
    assert unsupported.risk_level == "unknown"
    assert unsupported.rule_available is False


def test_rule_coverage_counts_unsupported_and_exclusions() -> None:
    assert len(ENVIRONMENTAL_RISK_RULES) == 21
    supported_by_crop = get_supported_crop_diseases()
    assert set(supported_by_crop.keys()) == {
        "apple",
        "bell_pepper",
        "cherry",
        "grape",
        "maize",
        "peach",
        "potato",
        "squash",
        "strawberry",
        "tomato",
    }
    assert supported_by_crop["apple"] == ("apple_scab", "black_rot", "cedar_apple_rust")
    assert supported_by_crop["tomato"] == (
        "late_blight",
        "early_blight",
        "leaf_mold",
        "bacterial_spot",
        "septoria_leaf_spot",
        "target_spot",
    )

    # All 4 unsupported diseases must stay unsupported
    assert set(UNSUPPORTED_DISEASE_REASONS.keys()) == {
        ("grape", "esca_black_measles"),
        ("orange", "huanglongbing_citrus_greening"),
        ("tomato", "tomato_yellow_leaf_curl_virus"),
        ("tomato", "tomato_mosaic_virus"),
    }
    for crop_code, disease_name in UNSUPPORTED_DISEASE_REASONS:
        assert (crop_code, disease_name) not in ENVIRONMENTAL_RISK_RULES
        res = assess_weather_disease_risk(
            crop_code=crop_code,
            disease_name=disease_name,
            temperature_c=25.0,
            relative_humidity_percent=90.0,
            precipitation_mm=5.0,
        )
        assert res.rule_available is False
        assert res.risk_level == "unknown"
        assert res.limitations is not None

    # Healthy and pest classes must never appear in ENVIRONMENTAL_RISK_RULES
    for _crop_code, disease_name in ENVIRONMENTAL_RISK_RULES:
        assert disease_name != "healthy"
        assert "spider_mite" not in disease_name


@pytest.mark.parametrize(
    ("crop_code", "disease_name", "temp_c", "rh", "rain_mm"),
    [
        ("apple", "apple_scab", 18.0, 92.0, 2.0),
        ("apple", "black_rot", 24.0, 88.0, 1.5),
        ("apple", "cedar_apple_rust", 18.0, 88.0, 1.5),
        ("bell_pepper", "bacterial_spot", 27.0, 88.0, 2.0),
        ("cherry", "powdery_mildew", 24.0, 86.0, 0.0),
        ("grape", "black_rot", 24.0, 88.0, 2.0),
        ("grape", "leaf_blight_isariopsis_leaf_spot", 25.0, 88.0, 2.0),
        ("maize", "cercospora_leaf_spot_gray_leaf_spot", 26.0, 92.0, 2.0),
        ("peach", "bacterial_spot", 27.0, 88.0, 1.0),
        ("potato", "early_blight", 26.0, 84.0, 1.0),
        ("potato", "late_blight", 18.0, 90.0, 2.5),
        ("squash", "powdery_mildew", 25.0, 86.0, 0.0),
        ("strawberry", "leaf_scorch", 22.0, 88.0, 1.5),
        ("tomato", "bacterial_spot", 27.0, 88.0, 2.0),
        ("tomato", "septoria_leaf_spot", 22.0, 92.0, 2.0),
        ("tomato", "target_spot", 26.0, 92.0, 2.0),
    ],
)
def test_all_16_new_rules_high_moderate_low_and_missing(
    crop_code: str,
    disease_name: str,
    temp_c: float,
    rh: float,
    rain_mm: float,
) -> None:
    rule = ENVIRONMENTAL_RISK_RULES[(crop_code, disease_name)]

    high = assess_weather_disease_risk(
        crop_code=crop_code,
        disease_name=disease_name,
        temperature_c=temp_c,
        relative_humidity_percent=rh,
        precipitation_mm=rain_mm,
    )
    assert high.risk_level == "high"
    assert high.rule_available is True
    assert high.rule_source is not None and "http" in high.rule_source
    assert high.limitations is not None

    # Moderate: temperature within range and moderate humidity
    moderate = assess_weather_disease_risk(
        crop_code=crop_code,
        disease_name=disease_name,
        temperature_c=rule.temp_min_c,
        relative_humidity_percent=rule.moderate_humidity_min_percent,
        precipitation_mm=0.0,
    )
    assert moderate.risk_level == "moderate"

    # Low: temperature outside range and low humidity
    low = assess_weather_disease_risk(
        crop_code=crop_code,
        disease_name=disease_name,
        temperature_c=rule.temp_max_c + 10.0,
        relative_humidity_percent=35.0,
        precipitation_mm=0.0,
    )
    assert low.risk_level == "low"

    # Missing weather variable must yield unknown, never treated as 0
    missing = assess_weather_disease_risk(
        crop_code=crop_code,
        disease_name=disease_name,
        temperature_c=temp_c,
        relative_humidity_percent=None,
        precipitation_mm=rain_mm,
    )
    assert missing.risk_level == "unknown"
    assert missing.rule_available is True


def test_cedar_apple_rust_caveat_and_powdery_mildew_rain_washoff() -> None:
    rust = assess_weather_disease_risk(
        crop_code="apple",
        disease_name="cedar_apple_rust",
        temperature_c=18.0,
        relative_humidity_percent=88.0,
        precipitation_mm=2.0,
    )
    assert rust.limitations is not None
    assert "Juniperus" in rust.limitations

    mildew_with_rain = assess_weather_disease_risk(
        crop_code="squash",
        disease_name="powdery_mildew",
        temperature_c=24.0,
        relative_humidity_percent=86.0,
        precipitation_mm=4.0,
    )
    assert any("wash spores" in f for f in mildew_with_rain.contributing_factors)

    # Single unrelated variable high (e.g. high humidity + rain when temp is out of range)
    # must not escalate to high risk
    out_of_temp = assess_weather_disease_risk(
        crop_code="tomato",
        disease_name="target_spot",
        temperature_c=8.0,
        relative_humidity_percent=95.0,
        precipitation_mm=5.0,
    )
    assert out_of_temp.risk_level == "moderate"
