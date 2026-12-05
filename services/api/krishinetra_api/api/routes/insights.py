"""Combined agricultural insights endpoint for authenticated farmers."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.routes.geospatial import to_geospatial_summary_response
from krishinetra_api.api.routes.weather import (
    to_current_weather_response,
    to_forecast_weather_response,
)
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.api.schemas.insights import (
    EnvironmentalRiskResponse,
    FarmerInsightsResponse,
    FarmerReportInsightResponseItem,
    PersistedPredictionInsightResponseItem,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.models.user import User
from krishinetra_api.services.insights import build_farmer_insights
from krishinetra_api.services.location import ResolvedLocation
from krishinetra_api.services.reports import ReportNotFound

router = APIRouter(prefix="/api/v1/insights", tags=["insights"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


@router.get(
    "/me",
    response_model=FarmerInsightsResponse,
    summary="Get combined agricultural insights for authenticated farmer",
    description=(
        "Return weather observations/forecast, owned reports, persisted AI predictions, "
        "regional reported activity, and weather-based environmental suitability risk as "
        "clearly separated sections."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Referenced report not found."},
        422: {"model": ErrorResponse, "description": "Invalid query parameter."},
        503: {"model": ErrorResponse, "description": "Insights service unavailable."},
    },
)
async def read_my_insights(
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    report_id: Annotated[UUID | None, Query(description="Optional owned report ID.")] = None,
    crop_code: Annotated[str | None, Query(min_length=1, max_length=40)] = None,
    disease_name: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
) -> FarmerInsightsResponse:
    weather_service = getattr(request.app.state, "weather_service", None)
    verified_resolver = getattr(request.app.state, "verified_coordinate_resolver", None)
    try:
        insights = await build_farmer_insights(
            session,
            user_id=user.id,
            weather_service=weather_service,
            report_id=report_id,
            crop_code=crop_code,
            disease_name=disease_name,
            verified_resolver=verified_resolver,
        )
    except ReportNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agricultural insights temporarily unavailable.",
        ) from None

    placeholder_loc = ResolvedLocation(
        latitude=0.0,
        longitude=0.0,
        source="report_location",
        district=insights.district,
        state=insights.state,
    )
    return FarmerInsightsResponse(
        district=insights.district,
        state=insights.state,
        weather_status=insights.weather_status,
        weather_note=insights.weather_note,
        current_weather=(
            to_current_weather_response(insights.current_weather, placeholder_loc)
            if insights.current_weather is not None
            else None
        ),
        forecast_weather=(
            to_forecast_weather_response(insights.forecast_weather, placeholder_loc)
            if insights.forecast_weather is not None
            else None
        ),
        farmer_reports=[
            FarmerReportInsightResponseItem(
                report_id=r.report_id,
                crop_code=r.crop_code,
                submission_type=r.submission_type,
                status=r.status,
                submitted_at=r.submitted_at,
            )
            for r in insights.farmer_reports
        ],
        persisted_predictions=[
            PersistedPredictionInsightResponseItem(
                prediction_id=p.prediction_id,
                report_id=p.report_id,
                model_name=p.model_name,
                model_version=p.model_version,
                predicted_class=p.predicted_class,
                confidence=p.confidence,
                created_at=p.created_at,
            )
            for p in insights.persisted_predictions
        ],
        regional_activity=to_geospatial_summary_response(insights.regional_activity),
        environmental_risk_assessments=[
            EnvironmentalRiskResponse(
                crop_code=a.crop_code,
                disease_name=a.disease_name,
                risk_level=a.risk_level,
                rule_available=a.rule_available,
                is_environmental_suitability_only=a.is_environmental_suitability_only,
                contributing_factors=list(a.contributing_factors),
                summary=a.summary,
                rule_source=a.rule_source,
                limitations=a.limitations,
                disclaimer=a.disclaimer,
            )
            for a in insights.environmental_risk_assessments
        ],
    )
