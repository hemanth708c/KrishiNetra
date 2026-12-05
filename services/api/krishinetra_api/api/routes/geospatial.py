"""Privacy-preserving geospatial disease intelligence endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.api.schemas.geospatial import (
    CropFrequencyResponseItem,
    DistrictDiseaseAggregateItem,
    GeospatialHotspotsResponse,
    GeospatialSummaryResponse,
    PredictionClassFrequencyResponseItem,
    SpatialHotspotClusterItem,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.models.user import User
from krishinetra_api.services.geospatial import (
    DEFAULT_GRID_DEGREES,
    MIN_HOTSPOT_REPORTS,
    GeospatialSummaryResult,
    get_disease_intelligence_summary,
    get_spatial_disease_hotspots,
)

router = APIRouter(prefix="/api/v1/geospatial", tags=["geospatial"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


def to_geospatial_summary_response(result: GeospatialSummaryResult) -> GeospatialSummaryResponse:
    return GeospatialSummaryResponse(
        status=result.status,
        window_days=result.window_days,
        window_start=result.window_start,
        window_end=result.window_end,
        total_reports_current_window=result.total_reports_current_window,
        total_reports_previous_window=result.total_reports_previous_window,
        reports_with_spatial_location=result.reports_with_spatial_location,
        district_summaries=[
            DistrictDiseaseAggregateItem(
                district=item.district,
                state=item.state,
                crop_code=item.crop_code,
                crop_name_en=item.crop_name_en,
                submission_type=item.submission_type,
                report_count=item.report_count,
            )
            for item in result.district_summaries
        ],
        crop_frequencies=[
            CropFrequencyResponseItem(
                crop_code=item.crop_code,
                crop_name_en=item.crop_name_en,
                report_count=item.report_count,
            )
            for item in result.crop_frequencies
        ],
        persisted_prediction_frequencies=[
            PredictionClassFrequencyResponseItem(
                class_label=item.class_label,
                prediction_count=item.prediction_count,
            )
            for item in result.persisted_prediction_frequencies
        ],
        note=result.note,
    )


@router.get(
    "/summary",
    response_model=GeospatialSummaryResponse,
    summary="Get district and crop disease activity summary",
    description=(
        "Aggregate reported disease activity by district and crop with temporal comparison "
        "without exposing individual farm or report coordinates."
    ),
    responses={
        **_AUTH_RESPONSES,
        422: {"model": ErrorResponse, "description": "Invalid query filter."},
        503: {"model": ErrorResponse, "description": "Geospatial summary unavailable."},
    },
)
def read_geospatial_summary(
    _: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    crop_code: Annotated[str | None, Query(min_length=1, max_length=40)] = None,
    district: Annotated[str | None, Query(min_length=2, max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> GeospatialSummaryResponse:
    try:
        result = get_disease_intelligence_summary(
            session,
            window_days=days,
            crop_code=crop_code,
            district=district,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Geospatial intelligence temporarily unavailable.",
        ) from None
    return to_geospatial_summary_response(result)


@router.get(
    "/hotspots",
    response_model=GeospatialHotspotsResponse,
    summary="Get coarse regional clusters of reported disease activity",
    description=(
        "Aggregate PostGIS report locations onto a coarse ~0.25 degree regional grid with "
        "minimum report and distinct-farmer thresholds."
    ),
    responses={
        **_AUTH_RESPONSES,
        422: {"model": ErrorResponse, "description": "Invalid query filter."},
        503: {"model": ErrorResponse, "description": "Geospatial hotspots unavailable."},
    },
)
def read_geospatial_hotspots(
    _: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    min_reports: Annotated[int, Query(ge=3, le=100)] = MIN_HOTSPOT_REPORTS,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> GeospatialHotspotsResponse:
    try:
        result = get_spatial_disease_hotspots(
            session,
            window_days=days,
            min_reports=min_reports,
            grid_degrees=DEFAULT_GRID_DEGREES,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Geospatial hotspots temporarily unavailable.",
        ) from None
    return GeospatialHotspotsResponse(
        status=result.status,
        method=result.method,
        window_days=result.window_days,
        min_report_threshold=result.min_report_threshold,
        min_distinct_farmers=result.min_distinct_farmers,
        grid_resolution_degrees=result.grid_resolution_degrees,
        total_spatial_reports=result.total_spatial_reports,
        hotspots=[
            SpatialHotspotClusterItem(
                grid_cell_id=h.grid_cell_id,
                grid_resolution_degrees=h.grid_resolution_degrees,
                region_district=h.region_district,
                region_state=h.region_state,
                report_count=h.report_count,
                distinct_farmer_count=h.distinct_farmer_count,
                classification=h.classification,
            )
            for h in result.hotspots
        ],
        note=result.note,
    )
