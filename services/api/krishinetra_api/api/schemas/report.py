"""Disease and pest report request and response schemas."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class ReportCreateRequest(BaseModel):
    """Payload to submit a crop disease or pest report."""

    model_config = ConfigDict(extra="forbid")

    crop_id: UUID = Field(description="Active crop ID from the crop catalogue.")
    crop_variety_id: UUID | None = Field(
        default=None,
        description="Optional active crop variety ID belonging to the selected crop.",
    )
    submission_type: Literal["disease", "pest"] = Field(
        default="disease",
        description="Whether the submission reports a crop disease or pest infestation.",
    )
    description: (
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=4000)] | None
    ) = Field(
        default=None,
        description="Optional farmer notes describing observed symptoms.",
    )

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Description must not be blank when provided.")
        return normalized


class ReportCropUpdateRequest(BaseModel):
    """Payload to update a report's selected crop after a model crop-mismatch prompt."""

    model_config = ConfigDict(extra="forbid")

    crop_id: UUID = Field(description="Confirmed active crop ID from the crop catalogue.")


class ReportResponse(BaseModel):
    """Permitted report details without internal storage keys or coordinates."""

    id: UUID
    crop_id: UUID
    crop_code: str | None = None
    crop_name_en: str | None = None
    crop_name_kn: str | None = None
    crop_variety_id: UUID | None = None
    crop_variety_code: str | None = None
    crop_variety_name_en: str | None = None
    crop_variety_name_kn: str | None = None
    submission_type: Literal["disease", "pest"]
    status: Literal["submitted", "in_review", "resolved", "rejected"]
    description: str | None
    has_image: bool
    submitted_at: datetime
    created_at: datetime
    updated_at: datetime


class ReportListResponse(BaseModel):
    """Paginated list of reports owned by the authenticated farmer."""

    items: list[ReportResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ReportImageUploadResponse(BaseModel):
    """Safe confirmation metadata for an uploaded report photograph."""

    report_id: UUID
    has_image: Literal[True] = True
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(ge=1)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
