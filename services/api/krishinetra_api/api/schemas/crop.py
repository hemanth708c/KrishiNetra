"""Crop catalogue and crop variety response schemas."""

from uuid import UUID

from pydantic import BaseModel, Field


class CropResponse(BaseModel):
    """Public crop master entry."""

    id: UUID
    code: str = Field(description="Stable machine-readable crop code.")
    name_en: str = Field(description="Crop name in English.")
    name_kn: str = Field(description="Crop name in Kannada.")


class CropListResponse(BaseModel):
    """Paginated list of active crops."""

    items: list[CropResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class CropVarietyResponse(BaseModel):
    """Public crop variety belonging to a specific crop."""

    id: UUID
    crop_id: UUID
    code: str = Field(description="Stable machine-readable variety code within the crop.")
    name_en: str = Field(description="Variety name in English.")
    name_kn: str = Field(description="Variety name in Kannada.")


class CropVarietyListResponse(BaseModel):
    """Paginated list of active varieties for a parent crop."""

    crop_id: UUID
    items: list[CropVarietyResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
