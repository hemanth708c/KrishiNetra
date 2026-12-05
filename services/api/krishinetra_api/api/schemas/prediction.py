"""Prediction, severity, and recommendation response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ClassProbabilityItem(BaseModel):
    """Single ranked candidate probability from the classification model."""

    class_label: str
    crop_code: str
    disease_name: str
    probability: float = Field(ge=0.0, le=1.0)


class SeverityAssessmentResponse(BaseModel):
    """Disease severity output (reports not_assessed unless a validated method exists)."""

    status: Literal["not_assessed", "assessed"]
    level: Literal["unknown", "none", "mild", "moderate", "severe"]
    method: str | None = None
    affected_area_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    note: str


class RecommendationResponse(BaseModel):
    """Curated preventive and management guidance separate from model inference."""

    available: bool
    guidance_level: Literal["curated", "general_precautionary"]
    summary: str
    preventive_practices: list[str]
    crop_management: list[str]
    monitoring: list[str]
    expert_consultation: str
    disclaimer: str


class PredictionResponse(BaseModel):
    """Safe persisted prediction response for an owned farmer report."""

    id: UUID
    report_id: UUID
    task: Literal["disease", "pest"]
    model_name: str
    model_version: str
    status: Literal["completed", "failed"]
    predicted_class: str
    crop_code: str
    detected_crop_code: str | None = None
    crop_mismatch: bool = False
    detected_condition_kind: Literal["disease", "pest", "healthy", "uncertain"] = "disease"
    disease_name: str | None = None
    top_candidate_class: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_threshold: float = Field(ge=0.0, le=1.0)
    is_uncertain: bool
    is_calibrated: bool
    ranked_probabilities: list[ClassProbabilityItem]
    severity: SeverityAssessmentResponse
    recommendations: RecommendationResponse
    disclaimer: str
    created_at: datetime
