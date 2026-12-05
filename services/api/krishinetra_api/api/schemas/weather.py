"""Weather API response schemas (coordinates omitted for farm privacy)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class WeatherCurrentResponse(BaseModel):
    """Metric current weather observation without exposing exact farm coordinates."""

    provider: str
    data_kind: Literal["current_observation"] = "current_observation"
    location_source: Literal["report_location", "verified_farm_location"]
    district: str | None = None
    state: str | None = None
    observed_at: str
    timezone: str
    timezone_abbreviation: str
    temperature_c: float
    relative_humidity_percent: float = Field(ge=0.0, le=100.0)
    precipitation_mm: float = Field(ge=0.0)
    wind_speed_kmh: float = Field(ge=0.0)
    weather_code: int
    weather_condition: str
    cache_hit: bool
    fetched_at: datetime
    limitations: str


class DailyForecastResponseItem(BaseModel):
    """Single day in a 7-day metric weather forecast."""

    forecast_date: date
    temperature_max_c: float
    temperature_min_c: float
    precipitation_sum_mm: float = Field(ge=0.0)
    relative_humidity_mean_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    weather_code: int
    weather_condition: str


class WeatherForecastResponse(BaseModel):
    """7-day metric weather forecast without exposing exact farm coordinates."""

    provider: str
    data_kind: Literal["forecast"] = "forecast"
    location_source: Literal["report_location", "verified_farm_location"]
    district: str | None = None
    state: str | None = None
    issued_at: datetime
    timezone: str
    timezone_abbreviation: str
    days: list[DailyForecastResponseItem]
    cache_hit: bool
    fetched_at: datetime
    limitations: str
