"""Authenticated farmer weather endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.api.schemas.weather import (
    DailyForecastResponseItem,
    WeatherCurrentResponse,
    WeatherForecastResponse,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.models.user import User
from krishinetra_api.services.location import (
    LocationUnavailableError,
    ResolvedLocation,
    VerifiedCoordinateResolver,
    resolve_farmer_weather_location,
)
from krishinetra_api.services.reports import ReportNotFound
from krishinetra_api.services.weather import (
    PROVIDER_LIMITATIONS,
    CurrentWeatherData,
    ForecastWeatherData,
    InvalidCoordinatesError,
    WeatherProviderResponseError,
    WeatherProviderUnavailableError,
    WeatherService,
)

router = APIRouter(prefix="/api/v1/weather", tags=["weather"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


def _get_weather_service(request: Request) -> WeatherService:
    service = getattr(request.app.state, "weather_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Weather service unavailable.",
        )
    return service


def _get_verified_resolver(request: Request) -> VerifiedCoordinateResolver | None:
    return getattr(request.app.state, "verified_coordinate_resolver", None)


def to_current_weather_response(
    weather: CurrentWeatherData, resolved: ResolvedLocation
) -> WeatherCurrentResponse:
    return WeatherCurrentResponse(
        provider=weather.provider,
        data_kind="current_observation",
        location_source=resolved.source,
        district=resolved.district,
        state=resolved.state,
        observed_at=weather.observed_at,
        timezone=weather.timezone,
        timezone_abbreviation=weather.timezone_abbreviation,
        temperature_c=weather.temperature_c,
        relative_humidity_percent=weather.relative_humidity_percent,
        precipitation_mm=weather.precipitation_mm,
        wind_speed_kmh=weather.wind_speed_kmh,
        weather_code=weather.weather_code,
        weather_condition=weather.weather_condition,
        cache_hit=weather.cache_hit,
        fetched_at=weather.fetched_at,
        limitations=PROVIDER_LIMITATIONS,
    )


def to_forecast_weather_response(
    forecast: ForecastWeatherData, resolved: ResolvedLocation
) -> WeatherForecastResponse:
    return WeatherForecastResponse(
        provider=forecast.provider,
        data_kind="forecast",
        location_source=resolved.source,
        district=resolved.district,
        state=resolved.state,
        issued_at=forecast.issued_at,
        timezone=forecast.timezone,
        timezone_abbreviation=forecast.timezone_abbreviation,
        days=[
            DailyForecastResponseItem(
                forecast_date=day.forecast_date,
                temperature_max_c=day.temperature_max_c,
                temperature_min_c=day.temperature_min_c,
                precipitation_sum_mm=day.precipitation_sum_mm,
                relative_humidity_mean_percent=day.relative_humidity_mean_percent,
                weather_code=day.weather_code,
                weather_condition=day.weather_condition,
            )
            for day in forecast.days
        ],
        cache_hit=forecast.cache_hit,
        fetched_at=forecast.fetched_at,
        limitations=PROVIDER_LIMITATIONS,
    )


def _resolve_location_or_http(
    session: Session,
    *,
    user_id: UUID,
    report_id: UUID | None,
    verified_resolver: VerifiedCoordinateResolver | None,
) -> ResolvedLocation:
    try:
        return resolve_farmer_weather_location(
            session,
            user_id=user_id,
            report_id=report_id,
            verified_resolver=verified_resolver,
        )
    except ReportNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except (LocationUnavailableError, InvalidCoordinatesError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Location resolution temporarily unavailable.",
        ) from None


@router.get(
    "/current",
    response_model=WeatherCurrentResponse,
    summary="Get current metric weather for farmer's verified location",
    description=(
        "Resolve verified coordinates from an owned report or verified farm location "
        "and return current Open-Meteo metric weather without exposing coordinates."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Referenced report not found."},
        422: {
            "model": ErrorResponse,
            "description": "No verified farm or report coordinates are available.",
        },
        502: {"model": ErrorResponse, "description": "Weather provider returned invalid data."},
        503: {"model": ErrorResponse, "description": "Weather provider unavailable."},
    },
)
async def get_current_weather(
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    report_id: Annotated[UUID | None, Query(description="Optional owned report ID.")] = None,
) -> WeatherCurrentResponse:
    service = _get_weather_service(request)
    resolved = _resolve_location_or_http(
        session,
        user_id=user.id,
        report_id=report_id,
        verified_resolver=_get_verified_resolver(request),
    )
    try:
        current = await service.get_current_weather(
            latitude=resolved.latitude,
            longitude=resolved.longitude,
        )
    except InvalidCoordinatesError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except WeatherProviderResponseError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from None
    except WeatherProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from None
    return to_current_weather_response(current, resolved)


@router.get(
    "/forecast",
    response_model=WeatherForecastResponse,
    summary="Get 7-day metric weather forecast for farmer's verified location",
    description=(
        "Resolve verified coordinates from an owned report or verified farm location "
        "and return a 7-day Open-Meteo metric forecast without exposing coordinates."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Referenced report not found."},
        422: {
            "model": ErrorResponse,
            "description": "No verified farm or report coordinates are available.",
        },
        502: {"model": ErrorResponse, "description": "Weather provider returned invalid data."},
        503: {"model": ErrorResponse, "description": "Weather provider unavailable."},
    },
)
async def get_weather_forecast(
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    report_id: Annotated[UUID | None, Query(description="Optional owned report ID.")] = None,
) -> WeatherForecastResponse:
    service = _get_weather_service(request)
    resolved = _resolve_location_or_http(
        session,
        user_id=user.id,
        report_id=report_id,
        verified_resolver=_get_verified_resolver(request),
    )
    try:
        forecast = await service.get_forecast(
            latitude=resolved.latitude,
            longitude=resolved.longitude,
        )
    except InvalidCoordinatesError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except WeatherProviderResponseError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from None
    except WeatherProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from None
    return to_forecast_weather_response(forecast, resolved)
