"""Privacy-preserving PostGIS geospatial disease intelligence and aggregation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from geoalchemy2 import Geometry
from sqlalchemy import Numeric, Select, cast, func, select
from sqlalchemy.orm import Session

from krishinetra_api.models.crop import Crop
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report

DEFAULT_GRID_DEGREES = 0.25
MIN_HOTSPOT_REPORTS = 5
MIN_HOTSPOT_DISTINCT_FARMERS = 2

GEOSPATIAL_PRIVACY_NOTE = (
    "Results aggregate reported disease activity at district or coarse regional grid level "
    "(~0.25 degree cells) with minimum cluster thresholds. Individual farm locations and "
    "unconfirmed outbreak claims are never exposed."
)


@dataclass(frozen=True)
class DistrictDiseaseAggregate:
    district: str
    state: str
    crop_code: str
    crop_name_en: str
    submission_type: str
    report_count: int


@dataclass(frozen=True)
class CropFrequencyItem:
    crop_code: str
    crop_name_en: str
    report_count: int


@dataclass(frozen=True)
class PredictionClassFrequencyItem:
    class_label: str
    prediction_count: int


@dataclass(frozen=True)
class GeospatialSummaryResult:
    status: Literal["available", "insufficient_data"]
    window_days: int
    window_start: datetime
    window_end: datetime
    total_reports_current_window: int
    total_reports_previous_window: int
    reports_with_spatial_location: int
    district_summaries: tuple[DistrictDiseaseAggregate, ...]
    crop_frequencies: tuple[CropFrequencyItem, ...]
    persisted_prediction_frequencies: tuple[PredictionClassFrequencyItem, ...]
    note: str


@dataclass(frozen=True)
class SpatialHotspotCluster:
    grid_cell_id: str
    grid_resolution_degrees: float
    region_district: str | None
    region_state: str | None
    report_count: int
    distinct_farmer_count: int
    classification: Literal["reported_disease_activity"]


@dataclass(frozen=True)
class GeospatialHotspotsResult:
    status: Literal["available", "insufficient_data"]
    method: str
    window_days: int
    min_report_threshold: int
    min_distinct_farmers: int
    grid_resolution_degrees: float
    total_spatial_reports: int
    hotspots: tuple[SpatialHotspotCluster, ...]
    note: str


def _apply_common_filters(
    stmt: Select[tuple[object, ...]],
    *,
    start_at: datetime,
    end_at: datetime,
    crop_code: str | None = None,
    district: str | None = None,
) -> Select[tuple[object, ...]]:
    stmt = stmt.where(Report.submitted_at >= start_at, Report.submitted_at < end_at)
    if crop_code is not None:
        stmt = stmt.where(func.lower(Crop.code) == crop_code.strip().casefold())
    if district is not None:
        stmt = stmt.where(func.lower(FarmerProfile.district) == district.strip().casefold())
    return stmt


def get_disease_intelligence_summary(
    session: Session,
    *,
    window_days: int = 30,
    crop_code: str | None = None,
    district: str | None = None,
    limit: int = 20,
    offset: int = 0,
    now: datetime | None = None,
) -> GeospatialSummaryResult:
    """Aggregate reported disease activity and persisted prediction counts in SQL."""
    ref_now = now or datetime.now(UTC)
    window_end = ref_now
    window_start = ref_now - timedelta(days=window_days)
    prev_start = window_start - timedelta(days=window_days)

    count_stmt = (
        select(func.count(Report.id))
        .select_from(Report)
        .join(Crop, Crop.id == Report.crop_id)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == Report.submitted_by_user_id)
    )
    current_total = int(
        session.scalar(
            _apply_common_filters(
                count_stmt,
                start_at=window_start,
                end_at=window_end,
                crop_code=crop_code,
                district=district,
            )
        )
        or 0
    )
    previous_total = int(
        session.scalar(
            _apply_common_filters(
                count_stmt,
                start_at=prev_start,
                end_at=window_start,
                crop_code=crop_code,
                district=district,
            )
        )
        or 0
    )
    spatial_total = int(
        session.scalar(
            _apply_common_filters(
                count_stmt.where(Report.location.is_not(None)),
                start_at=window_start,
                end_at=window_end,
                crop_code=crop_code,
                district=district,
            )
        )
        or 0
    )

    district_expr = func.coalesce(FarmerProfile.district, "Unspecified")
    state_expr = func.coalesce(FarmerProfile.state, "Unspecified")
    district_stmt = (
        select(
            district_expr.label("district"),
            state_expr.label("state"),
            Crop.code.label("crop_code"),
            Crop.name_en.label("crop_name_en"),
            Report.submission_type.label("submission_type"),
            func.count(Report.id).label("report_count"),
        )
        .select_from(Report)
        .join(Crop, Crop.id == Report.crop_id)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == Report.submitted_by_user_id)
    )
    district_stmt = (
        _apply_common_filters(
            district_stmt,
            start_at=window_start,
            end_at=window_end,
            crop_code=crop_code,
            district=district,
        )
        .group_by(district_expr, state_expr, Crop.code, Crop.name_en, Report.submission_type)
        .order_by(func.count(Report.id).desc(), district_expr.asc(), Crop.code.asc())
        .limit(limit)
        .offset(offset)
    )
    district_rows = [
        DistrictDiseaseAggregate(
            district=str(row.district),
            state=str(row.state),
            crop_code=str(row.crop_code),
            crop_name_en=str(row.crop_name_en),
            submission_type=str(row.submission_type),
            report_count=int(row.report_count),
        )
        for row in session.execute(district_stmt).all()
    ]

    crop_stmt = (
        select(
            Crop.code.label("crop_code"),
            Crop.name_en.label("crop_name_en"),
            func.count(Report.id).label("report_count"),
        )
        .select_from(Report)
        .join(Crop, Crop.id == Report.crop_id)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == Report.submitted_by_user_id)
    )
    crop_stmt = (
        _apply_common_filters(
            crop_stmt,
            start_at=window_start,
            end_at=window_end,
            crop_code=crop_code,
            district=district,
        )
        .group_by(Crop.code, Crop.name_en)
        .order_by(func.count(Report.id).desc(), Crop.code.asc())
        .limit(limit)
    )
    crop_rows = [
        CropFrequencyItem(
            crop_code=str(row.crop_code),
            crop_name_en=str(row.crop_name_en),
            report_count=int(row.report_count),
        )
        for row in session.execute(crop_stmt).all()
    ]

    pred_stmt = (
        select(
            Prediction.class_label.label("class_label"),
            func.count(Prediction.id).label("prediction_count"),
        )
        .select_from(Prediction)
        .join(Report, Report.id == Prediction.report_id)
        .join(Crop, Crop.id == Report.crop_id)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == Report.submitted_by_user_id)
        .where(Prediction.status == "completed", Prediction.class_label.is_not(None))
    )
    pred_stmt = (
        _apply_common_filters(
            pred_stmt,
            start_at=window_start,
            end_at=window_end,
            crop_code=crop_code,
            district=district,
        )
        .group_by(Prediction.class_label)
        .order_by(func.count(Prediction.id).desc(), Prediction.class_label.asc())
        .limit(limit)
    )
    pred_rows = [
        PredictionClassFrequencyItem(
            class_label=str(row.class_label),
            prediction_count=int(row.prediction_count),
        )
        for row in session.execute(pred_stmt).all()
    ]

    if current_total == 0:
        return GeospatialSummaryResult(
            status="insufficient_data",
            window_days=window_days,
            window_start=window_start,
            window_end=window_end,
            total_reports_current_window=0,
            total_reports_previous_window=previous_total,
            reports_with_spatial_location=0,
            district_summaries=(),
            crop_frequencies=(),
            persisted_prediction_frequencies=(),
            note=(
                "Insufficient reported disease activity in the selected window. "
                + GEOSPATIAL_PRIVACY_NOTE
            ),
        )

    return GeospatialSummaryResult(
        status="available",
        window_days=window_days,
        window_start=window_start,
        window_end=window_end,
        total_reports_current_window=current_total,
        total_reports_previous_window=previous_total,
        reports_with_spatial_location=spatial_total,
        district_summaries=tuple(district_rows),
        crop_frequencies=tuple(crop_rows),
        persisted_prediction_frequencies=tuple(pred_rows),
        note=GEOSPATIAL_PRIVACY_NOTE,
    )


def get_spatial_disease_hotspots(
    session: Session,
    *,
    window_days: int = 30,
    min_reports: int = MIN_HOTSPOT_REPORTS,
    min_distinct_farmers: int = MIN_HOTSPOT_DISTINCT_FARMERS,
    grid_degrees: float = DEFAULT_GRID_DEGREES,
    limit: int = 20,
    offset: int = 0,
    now: datetime | None = None,
) -> GeospatialHotspotsResult:
    """Aggregate PostGIS spatial clusters using ST_SnapToGrid with privacy thresholds."""
    ref_now = now or datetime.now(UTC)
    window_start = ref_now - timedelta(days=window_days)

    spatial_count = int(
        session.scalar(
            select(func.count(Report.id)).where(
                Report.location.is_not(None),
                Report.submitted_at >= window_start,
                Report.submitted_at < ref_now,
            )
        )
        or 0
    )

    if spatial_count < min_reports:
        return GeospatialHotspotsResult(
            status="insufficient_data",
            method="postgis_st_snaptogrid",
            window_days=window_days,
            min_report_threshold=min_reports,
            min_distinct_farmers=min_distinct_farmers,
            grid_resolution_degrees=grid_degrees,
            total_spatial_reports=spatial_count,
            hotspots=(),
            note=(
                f"Insufficient georeferenced reports ({spatial_count}) to identify regional "
                f"activity clusters (minimum {min_reports} reports across {min_distinct_farmers} "
                "distinct farmers required)."
            ),
        )

    snapped = func.ST_SnapToGrid(cast(Report.location, Geometry), grid_degrees)
    lat_band = func.round(cast(func.ST_Y(snapped), Numeric), 2)
    lon_band = func.round(cast(func.ST_X(snapped), Numeric), 2)

    cluster_stmt = (
        select(
            lat_band.label("lat_band"),
            lon_band.label("lon_band"),
            func.max(FarmerProfile.district).label("region_district"),
            func.max(FarmerProfile.state).label("region_state"),
            func.count(Report.id).label("report_count"),
            func.count(func.distinct(Report.submitted_by_user_id)).label("distinct_farmers"),
        )
        .select_from(Report)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == Report.submitted_by_user_id)
        .where(
            Report.location.is_not(None),
            Report.submitted_at >= window_start,
            Report.submitted_at < ref_now,
        )
        .group_by(snapped, lat_band, lon_band)
        .having(
            func.count(Report.id) >= min_reports,
            func.count(func.distinct(Report.submitted_by_user_id)) >= min_distinct_farmers,
        )
        .order_by(func.count(Report.id).desc(), lat_band.asc(), lon_band.asc())
        .limit(limit)
        .offset(offset)
    )

    hotspots = [
        SpatialHotspotCluster(
            grid_cell_id=f"cell_{float(row.lat_band):.2f}_{float(row.lon_band):.2f}",
            grid_resolution_degrees=grid_degrees,
            region_district=row.region_district,
            region_state=row.region_state,
            report_count=int(row.report_count),
            distinct_farmer_count=int(row.distinct_farmers),
            classification="reported_disease_activity",
        )
        for row in session.execute(cluster_stmt).all()
    ]

    if not hotspots:
        return GeospatialHotspotsResult(
            status="insufficient_data",
            method="postgis_st_snaptogrid",
            window_days=window_days,
            min_report_threshold=min_reports,
            min_distinct_farmers=min_distinct_farmers,
            grid_resolution_degrees=grid_degrees,
            total_spatial_reports=spatial_count,
            hotspots=(),
            note=(
                "No regional grid cell met the minimum report and distinct-farmer privacy "
                "thresholds for reported disease activity."
            ),
        )

    return GeospatialHotspotsResult(
        status="available",
        method="postgis_st_snaptogrid",
        window_days=window_days,
        min_report_threshold=min_reports,
        min_distinct_farmers=min_distinct_farmers,
        grid_resolution_degrees=grid_degrees,
        total_spatial_reports=spatial_count,
        hotspots=tuple(hotspots),
        note=(
            "Clusters represent reported disease activity aggregated at ~0.25 degree cells, "
            "not confirmed epidemiological outbreaks."
        ),
    )
