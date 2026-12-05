"""Combined agricultural insights separating weather, reports, predictions, and risk."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.services.geospatial import (
    GeospatialSummaryResult,
    get_disease_intelligence_summary,
)
from krishinetra_api.services.location import (
    LocationUnavailableError,
    VerifiedCoordinateResolver,
    resolve_farmer_weather_location,
)
from krishinetra_api.services.risk_assessment import (
    EnvironmentalRiskResult,
    assess_weather_disease_risk,
)
from krishinetra_api.services.weather import (
    CurrentWeatherData,
    ForecastWeatherData,
    WeatherProviderResponseError,
    WeatherProviderUnavailableError,
    WeatherService,
)


@dataclass(frozen=True)
class FarmerReportInsightItem:
    report_id: UUID
    crop_code: str
    submission_type: str
    status: str
    submitted_at: datetime


@dataclass(frozen=True)
class PersistedPredictionInsightItem:
    prediction_id: UUID
    report_id: UUID
    model_name: str
    model_version: str
    predicted_class: str
    confidence: float
    created_at: datetime


@dataclass(frozen=True)
class CombinedAgriculturalInsights:
    """Structured multi-source insights that never conflate risk with diagnosis."""

    district: str | None
    state: str | None
    weather_status: Literal["available", "location_unavailable", "provider_unavailable"]
    weather_note: str
    current_weather: CurrentWeatherData | None
    forecast_weather: ForecastWeatherData | None
    farmer_reports: tuple[FarmerReportInsightItem, ...]
    persisted_predictions: tuple[PersistedPredictionInsightItem, ...]
    regional_activity: GeospatialSummaryResult
    environmental_risk_assessments: tuple[EnvironmentalRiskResult, ...]


async def build_farmer_insights(
    session: Session,
    *,
    user_id: UUID,
    weather_service: WeatherService | None,
    report_id: UUID | None = None,
    crop_code: str | None = None,
    disease_name: str | None = None,
    verified_resolver: VerifiedCoordinateResolver | None = None,
) -> CombinedAgriculturalInsights:
    """Assemble weather, farmer reports, persisted predictions, regional data, and risk."""
    profile = session.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user_id))
    district = profile.district if profile is not None else None
    state = profile.state if profile is not None else None

    recent_reports = list(
        session.scalars(
            select(Report)
            .options(selectinload(Report.crop))
            .where(Report.submitted_by_user_id == user_id)
            .order_by(Report.submitted_at.desc(), Report.created_at.desc(), Report.id.desc())
            .limit(5)
        )
    )
    report_items = tuple(
        FarmerReportInsightItem(
            report_id=r.id,
            crop_code=r.crop.code if r.crop is not None else "",
            submission_type=r.submission_type,
            status=r.status,
            submitted_at=r.submitted_at,
        )
        for r in recent_reports
    )

    report_ids = [r.id for r in recent_reports]
    prediction_items: tuple[PersistedPredictionInsightItem, ...] = ()
    if report_ids:
        preds = list(
            session.scalars(
                select(Prediction)
                .where(Prediction.report_id.in_(report_ids), Prediction.status == "completed")
                .order_by(Prediction.created_at.desc(), Prediction.id.desc())
                .limit(5)
            )
        )
        prediction_items = tuple(
            PersistedPredictionInsightItem(
                prediction_id=p.id,
                report_id=p.report_id,
                model_name=p.model_name,
                model_version=p.model_version,
                predicted_class=p.class_label or "uncertain",
                confidence=float(p.confidence or 0.0),
                created_at=p.created_at,
            )
            for p in preds
        )

    regional_activity = get_disease_intelligence_summary(
        session,
        window_days=30,
        crop_code=crop_code,
        district=district,
        limit=10,
        offset=0,
    )

    current_weather: CurrentWeatherData | None = None
    forecast_weather: ForecastWeatherData | None = None
    weather_status: Literal["available", "location_unavailable", "provider_unavailable"]
    weather_note: str

    if weather_service is None:
        weather_status = "provider_unavailable"
        weather_note = "Weather provider is not configured."
    else:
        try:
            resolved = resolve_farmer_weather_location(
                session,
                user_id=user_id,
                report_id=report_id,
                verified_resolver=verified_resolver,
            )
        except LocationUnavailableError as exc:
            weather_status = "location_unavailable"
            weather_note = str(exc)
        else:
            try:
                current_weather = await weather_service.get_current_weather(
                    latitude=resolved.latitude,
                    longitude=resolved.longitude,
                )
                forecast_weather = await weather_service.get_forecast(
                    latitude=resolved.latitude,
                    longitude=resolved.longitude,
                )
                weather_status = "available"
                weather_note = (
                    f"Weather retrieved via Open-Meteo from {resolved.source} "
                    "(coordinates omitted for privacy)."
                )
            except (WeatherProviderUnavailableError, WeatherProviderResponseError):
                weather_status = "provider_unavailable"
                weather_note = "Weather provider is temporarily unavailable."

    assessments: list[EnvironmentalRiskResult] = []
    if crop_code and disease_name:
        assessments.append(
            assess_weather_disease_risk(
                crop_code=crop_code,
                disease_name=disease_name,
                temperature_c=current_weather.temperature_c if current_weather else None,
                relative_humidity_percent=(
                    current_weather.relative_humidity_percent if current_weather else None
                ),
                precipitation_mm=current_weather.precipitation_mm if current_weather else None,
            )
        )

    return CombinedAgriculturalInsights(
        district=district,
        state=state,
        weather_status=weather_status,
        weather_note=weather_note,
        current_weather=current_weather,
        forecast_weather=forecast_weather,
        farmer_reports=report_items,
        persisted_predictions=prediction_items,
        regional_activity=regional_activity,
        environmental_risk_assessments=tuple(assessments),
    )
