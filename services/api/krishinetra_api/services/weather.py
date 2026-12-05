"""Asynchronous Open-Meteo weather provider client with TTL caching and validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol, runtime_checkable

import httpx2

from krishinetra_api.core.config import WeatherSettings

PROVIDER_NAME = "open-meteo"
PROVIDER_LIMITATIONS = (
    "Weather data is retrieved from Open-Meteo and represents modeled/reanalysis or forecast "
    "grid values rather than an on-farm physical weather station."
)

_WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class InvalidCoordinatesError(ValueError):
    """Raised when latitude or longitude is non-finite or out of geographic bounds."""


class WeatherProviderUnavailableError(RuntimeError):
    """Raised when the external weather provider times out or cannot be reached."""


class WeatherProviderResponseError(RuntimeError):
    """Raised when the external weather provider returns an invalid or malformed payload."""


@dataclass(frozen=True)
class CurrentWeatherData:
    """Validated metric current weather observation from Open-Meteo."""

    provider: str
    data_kind: str
    observed_at: str
    timezone: str
    timezone_abbreviation: str
    temperature_c: float
    relative_humidity_percent: float
    precipitation_mm: float
    wind_speed_kmh: float
    weather_code: int
    weather_condition: str
    cache_hit: bool
    fetched_at: datetime


@dataclass(frozen=True)
class DailyForecastItem:
    """Validated metric single-day forecast entry."""

    forecast_date: date
    temperature_max_c: float
    temperature_min_c: float
    precipitation_sum_mm: float
    relative_humidity_mean_percent: float | None
    weather_code: int
    weather_condition: str


@dataclass(frozen=True)
class ForecastWeatherData:
    """Validated 7-day metric weather forecast from Open-Meteo."""

    provider: str
    data_kind: str
    issued_at: datetime
    timezone: str
    timezone_abbreviation: str
    days: tuple[DailyForecastItem, ...]
    cache_hit: bool
    fetched_at: datetime


@runtime_checkable
class WeatherService(Protocol):
    """Interface for weather retrieval (real Open-Meteo client or test double)."""

    async def get_current_weather(
        self, *, latitude: float, longitude: float
    ) -> CurrentWeatherData: ...

    async def get_forecast(self, *, latitude: float, longitude: float) -> ForecastWeatherData: ...


def validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    """Validate finite WGS84 latitude and longitude bounds."""
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        raise InvalidCoordinatesError("Coordinates must be finite numbers.")
    if latitude < -90.0 or latitude > 90.0:
        raise InvalidCoordinatesError("Latitude must be between -90 and 90 degrees.")
    if longitude < -180.0 or longitude > 180.0:
        raise InvalidCoordinatesError("Longitude must be between -180 and 180 degrees.")
    return float(latitude), float(longitude)


def describe_wmo_weather_code(code: int) -> str:
    """Translate a WMO weather code into a concise human-readable condition."""
    return _WMO_WEATHER_CODES.get(code, "Unknown conditions")


def _require_float(value: Any, *, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise WeatherProviderResponseError(f"Malformed weather field: {field_name}.")
    num = float(value)
    if not math.isfinite(num):
        raise WeatherProviderResponseError(f"Non-finite weather field: {field_name}.")
    return num


def _require_optional_float(value: Any, *, field_name: str) -> float | None:
    if value is None:
        return None
    return _require_float(value, field_name=field_name)


def _require_int(value: Any, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WeatherProviderResponseError(f"Malformed weather integer field: {field_name}.")
    return value


@dataclass
class _CacheEntry:
    value: CurrentWeatherData | ForecastWeatherData
    expires_at: datetime


class OpenMeteoWeatherService:
    """Async Open-Meteo HTTP client with strict validation and bounded TTL cache."""

    def __init__(
        self,
        settings: WeatherSettings | None = None,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or WeatherSettings()
        self._transport = transport
        self._cache: dict[tuple[str, float, float], _CacheEntry] = {}

    def _cache_key(self, kind: str, latitude: float, longitude: float) -> tuple[str, float, float]:
        precision = self._settings.coordinate_precision_decimals
        return (kind, round(latitude, precision), round(longitude, precision))

    def _get_cached(
        self, key: tuple[str, float, float], now: datetime
    ) -> CurrentWeatherData | ForecastWeatherData | None:
        entry = self._cache.get(key)
        if entry is None:
            return None
        if now >= entry.expires_at:
            self._cache.pop(key, None)
            return None
        return entry.value

    def _put_cached(
        self,
        key: tuple[str, float, float],
        value: CurrentWeatherData | ForecastWeatherData,
        *,
        ttl_seconds: int,
        now: datetime,
    ) -> None:
        if ttl_seconds <= 0:
            return
        if len(self._cache) >= self._settings.max_cache_entries and key not in self._cache:
            expired = [k for k, entry in self._cache.items() if now >= entry.expires_at]
            for k in expired:
                self._cache.pop(k, None)
            if len(self._cache) >= self._settings.max_cache_entries:
                oldest_key = next(iter(self._cache))
                self._cache.pop(oldest_key, None)
        self._cache[key] = _CacheEntry(
            value=value,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )

    async def _request_open_meteo(self, params: dict[str, Any]) -> dict[str, Any]:
        timeout = httpx2.Timeout(
            connect=self._settings.connect_timeout_seconds,
            read=self._settings.read_timeout_seconds,
            write=self._settings.read_timeout_seconds,
            pool=self._settings.connect_timeout_seconds,
        )
        try:
            async with httpx2.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.get(self._settings.provider_base_url, params=params)
        except httpx2.TimeoutException:
            raise WeatherProviderUnavailableError("Weather provider request timed out.") from None
        except httpx2.HTTPError:
            raise WeatherProviderUnavailableError(
                "Weather provider is currently unreachable."
            ) from None

        if response.status_code >= 500 or response.status_code == 429:
            raise WeatherProviderUnavailableError("Weather provider is temporarily unavailable.")
        if response.status_code != 200:
            raise WeatherProviderResponseError("Weather provider rejected the location request.")

        try:
            payload = response.json()
        except ValueError:
            raise WeatherProviderResponseError("Weather provider returned invalid JSON.") from None

        if not isinstance(payload, dict) or payload.get("error") is True:
            raise WeatherProviderResponseError("Weather provider returned an error payload.")
        return payload

    async def get_current_weather(self, *, latitude: float, longitude: float) -> CurrentWeatherData:
        lat, lon = validate_coordinates(latitude, longitude)
        now = datetime.now(UTC)
        key = self._cache_key("current", lat, lon)
        cached = self._get_cached(key, now)
        if isinstance(cached, CurrentWeatherData):
            return CurrentWeatherData(
                provider=cached.provider,
                data_kind=cached.data_kind,
                observed_at=cached.observed_at,
                timezone=cached.timezone,
                timezone_abbreviation=cached.timezone_abbreviation,
                temperature_c=cached.temperature_c,
                relative_humidity_percent=cached.relative_humidity_percent,
                precipitation_mm=cached.precipitation_mm,
                wind_speed_kmh=cached.wind_speed_kmh,
                weather_code=cached.weather_code,
                weather_condition=cached.weather_condition,
                cache_hit=True,
                fetched_at=cached.fetched_at,
            )

        payload = await self._request_open_meteo(
            {
                "latitude": lat,
                "longitude": lon,
                "current": (
                    "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code"
                ),
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "precipitation_unit": "mm",
                "timezone": "auto",
            }
        )
        current = payload.get("current")
        if not isinstance(current, dict):
            raise WeatherProviderResponseError("Weather response missing current observations.")

        tz = payload.get("timezone")
        tz_abbr = payload.get("timezone_abbreviation")
        obs_time = current.get("time")
        if not isinstance(tz, str) or not tz or not isinstance(obs_time, str) or not obs_time:
            raise WeatherProviderResponseError("Weather response missing timezone or time.")

        weather_code = _require_int(current.get("weather_code"), field_name="weather_code")
        result = CurrentWeatherData(
            provider=PROVIDER_NAME,
            data_kind="current_observation",
            observed_at=obs_time,
            timezone=tz,
            timezone_abbreviation=str(tz_abbr or ""),
            temperature_c=_require_float(
                current.get("temperature_2m"), field_name="temperature_2m"
            ),
            relative_humidity_percent=_require_float(
                current.get("relative_humidity_2m"), field_name="relative_humidity_2m"
            ),
            precipitation_mm=_require_float(
                current.get("precipitation"), field_name="precipitation"
            ),
            wind_speed_kmh=_require_float(
                current.get("wind_speed_10m"), field_name="wind_speed_10m"
            ),
            weather_code=weather_code,
            weather_condition=describe_wmo_weather_code(weather_code),
            cache_hit=False,
            fetched_at=now,
        )
        self._put_cached(key, result, ttl_seconds=self._settings.current_cache_ttl_seconds, now=now)
        return result

    async def get_forecast(self, *, latitude: float, longitude: float) -> ForecastWeatherData:
        lat, lon = validate_coordinates(latitude, longitude)
        now = datetime.now(UTC)
        key = self._cache_key("forecast", lat, lon)
        cached = self._get_cached(key, now)
        if isinstance(cached, ForecastWeatherData):
            return ForecastWeatherData(
                provider=cached.provider,
                data_kind=cached.data_kind,
                issued_at=cached.issued_at,
                timezone=cached.timezone,
                timezone_abbreviation=cached.timezone_abbreviation,
                days=cached.days,
                cache_hit=True,
                fetched_at=cached.fetched_at,
            )

        payload = await self._request_open_meteo(
            {
                "latitude": lat,
                "longitude": lon,
                "daily": (
                    "weather_code,temperature_2m_max,temperature_2m_min,"
                    "precipitation_sum,relative_humidity_2m_mean"
                ),
                "forecast_days": 7,
                "temperature_unit": "celsius",
                "precipitation_unit": "mm",
                "timezone": "auto",
            }
        )
        daily = payload.get("daily")
        if not isinstance(daily, dict):
            raise WeatherProviderResponseError("Weather response missing daily forecast.")

        tz = payload.get("timezone")
        tz_abbr = payload.get("timezone_abbreviation")
        if not isinstance(tz, str) or not tz:
            raise WeatherProviderResponseError("Weather response missing timezone.")

        times = daily.get("time")
        tmax = daily.get("temperature_2m_max")
        tmin = daily.get("temperature_2m_min")
        precip = daily.get("precipitation_sum")
        codes = daily.get("weather_code")
        humidity = daily.get("relative_humidity_2m_mean")

        if not all(
            isinstance(arr, list) and len(arr) > 0 for arr in (times, tmax, tmin, precip, codes)
        ):
            raise WeatherProviderResponseError("Weather response missing required daily arrays.")

        n_days = len(times)
        if not all(len(arr) == n_days for arr in (tmax, tmin, precip, codes)):
            raise WeatherProviderResponseError("Mismatched daily forecast array lengths.")
        if humidity is not None and (not isinstance(humidity, list) or len(humidity) != n_days):
            raise WeatherProviderResponseError("Mismatched daily humidity array length.")

        days: list[DailyForecastItem] = []
        for idx in range(n_days):
            raw_date = times[idx]
            if not isinstance(raw_date, str):
                raise WeatherProviderResponseError("Malformed forecast date.")
            try:
                parsed_date = date.fromisoformat(raw_date)
            except ValueError:
                raise WeatherProviderResponseError("Invalid ISO forecast date.") from None

            code = _require_int(codes[idx], field_name="daily.weather_code")
            hum_val = (
                _require_optional_float(humidity[idx], field_name="daily.relative_humidity_2m_mean")
                if humidity is not None
                else None
            )
            days.append(
                DailyForecastItem(
                    forecast_date=parsed_date,
                    temperature_max_c=_require_float(
                        tmax[idx], field_name="daily.temperature_2m_max"
                    ),
                    temperature_min_c=_require_float(
                        tmin[idx], field_name="daily.temperature_2m_min"
                    ),
                    precipitation_sum_mm=_require_float(
                        precip[idx], field_name="daily.precipitation_sum"
                    ),
                    relative_humidity_mean_percent=hum_val,
                    weather_code=code,
                    weather_condition=describe_wmo_weather_code(code),
                )
            )

        result = ForecastWeatherData(
            provider=PROVIDER_NAME,
            data_kind="forecast",
            issued_at=now,
            timezone=tz,
            timezone_abbreviation=str(tz_abbr or ""),
            days=tuple(days),
            cache_hit=False,
            fetched_at=now,
        )
        self._put_cached(
            key, result, ttl_seconds=self._settings.forecast_cache_ttl_seconds, now=now
        )
        return result
