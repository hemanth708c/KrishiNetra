"""Privacy-preserving geospatial disease intelligence response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DistrictDiseaseAggregateItem(BaseModel):
    """District-level reported disease/pest count."""

    district: str
    state: str
    crop_code: str
    crop_name_en: str
    submission_type: str
    report_count: int = Field(ge=0)


class CropFrequencyResponseItem(BaseModel):
    """Crop-level reported activity count."""

    crop_code: str
    crop_name_en: str
    report_count: int = Field(ge=0)


class PredictionClassFrequencyResponseItem(BaseModel):
    """Persisted AI prediction class frequency, separate from raw report counts."""

    class_label: str
    prediction_count: int = Field(ge=0)


class GeospatialSummaryResponse(BaseModel):
    """Aggregated district, crop, temporal, and prediction summary."""

    status: Literal["available", "insufficient_data"]
    window_days: int = Field(ge=1)
    window_start: datetime
    window_end: datetime
    total_reports_current_window: int = Field(ge=0)
    total_reports_previous_window: int = Field(ge=0)
    reports_with_spatial_location: int = Field(ge=0)
    district_summaries: list[DistrictDiseaseAggregateItem]
    crop_frequencies: list[CropFrequencyResponseItem]
    persisted_prediction_frequencies: list[PredictionClassFrequencyResponseItem]
    note: str


class SpatialHotspotClusterItem(BaseModel):
    """Coarse regional grid cluster of reported disease activity."""

    grid_cell_id: str
    grid_resolution_degrees: float = Field(gt=0.0)
    region_district: str | None = None
    region_state: str | None = None
    report_count: int = Field(ge=1)
    distinct_farmer_count: int = Field(ge=1)
    classification: Literal["reported_disease_activity"] = "reported_disease_activity"


class GeospatialHotspotsResponse(BaseModel):
    """Regional reported-activity clusters meeting minimum privacy thresholds."""

    status: Literal["available", "insufficient_data"]
    method: str
    window_days: int = Field(ge=1)
    min_report_threshold: int = Field(ge=1)
    min_distinct_farmers: int = Field(ge=1)
    grid_resolution_degrees: float = Field(gt=0.0)
    total_spatial_reports: int = Field(ge=0)
    hotspots: list[SpatialHotspotClusterItem]
    note: str
