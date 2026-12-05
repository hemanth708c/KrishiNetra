"""Environmental disease risk and combined farmer insights schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from krishinetra_api.api.schemas.geospatial import GeospatialSummaryResponse
from krishinetra_api.api.schemas.weather import WeatherCurrentResponse, WeatherForecastResponse


class EnvironmentalRiskResponse(BaseModel):
    """Rule-based weather-suitability risk assessment (never a confirmed diagnosis)."""

    crop_code: str
    disease_name: str
    risk_level: Literal["low", "moderate", "high", "unknown"]
    rule_available: bool
    is_environmental_suitability_only: Literal[True] = True
    contributing_factors: list[str]
    summary: str
    rule_source: str | None = None
    limitations: str | None = None
    disclaimer: str


class FarmerReportInsightResponseItem(BaseModel):
    """Summary of an owned farmer report without exposing coordinates or storage keys."""

    report_id: UUID
    crop_code: str
    submission_type: str
    status: str
    submitted_at: datetime


class PersistedPredictionInsightResponseItem(BaseModel):
    """Summary of an actual persisted AI prediction."""

    prediction_id: UUID
    report_id: UUID
    model_name: str
    model_version: str
    predicted_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    created_at: datetime


class FarmerInsightsResponse(BaseModel):
    """Combined agricultural insights keeping each data source clearly separated."""

    district: str | None = None
    state: str | None = None
    weather_status: Literal["available", "location_unavailable", "provider_unavailable"]
    weather_note: str
    current_weather: WeatherCurrentResponse | None = None
    forecast_weather: WeatherForecastResponse | None = None
    farmer_reports: list[FarmerReportInsightResponseItem]
    persisted_predictions: list[PersistedPredictionInsightResponseItem]
    regional_activity: GeospatialSummaryResponse
    environmental_risk_assessments: list[EnvironmentalRiskResponse]
