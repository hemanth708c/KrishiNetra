"""Farmer profile request and response schemas."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        raise ValueError("Value must not be blank when provided.")
    return normalized


def _normalize_required_text(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Value must not be blank.")
    return normalized


class _FarmerProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_name: (
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=160)] | None
    ) = Field(default=None, description="Optional farm name.")
    village: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=120)] | None = (
        Field(default=None, description="Optional village or locality name.")
    )
    taluk: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=120)] | None = (
        Field(default=None, description="Optional taluk or sub-district name.")
    )
    district: (
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=120)] | None
    ) = Field(default=None, description="Optional district name.")
    state: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=80)] = Field(
        default="Karnataka", description="State name; defaults to Karnataka."
    )

    @field_validator("farm_name", "village", "taluk", "district")
    @classmethod
    def normalize_optional_fields(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)

    @field_validator("state")
    @classmethod
    def normalize_state(cls, value: str) -> str:
        return _normalize_required_text(value)


class FarmerProfileCreateRequest(_FarmerProfileRequest):
    """Payload to create the authenticated farmer's profile."""


class FarmerProfileUpdateRequest(_FarmerProfileRequest):
    """Payload to update the authenticated farmer's profile."""

    display_name: (
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=150)] | None
    ) = Field(default=None, description="Optional updated display name for the farmer.")
    preferred_language: Literal["en", "kn"] | None = Field(
        default=None, description="Optional updated UI language preference ('en' or 'kn')."
    )

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null_user_fields(self) -> "FarmerProfileUpdateRequest":
        if "display_name" in self.model_fields_set and self.display_name is None:
            raise ValueError("display_name cannot be null.")
        if "preferred_language" in self.model_fields_set and self.preferred_language is None:
            raise ValueError("preferred_language cannot be null.")
        return self


class FarmerProfileResponse(BaseModel):
    """Farmer profile view combined with safe user-facing identity fields."""

    id: UUID
    user_id: UUID
    display_name: str
    phone_number: str | None
    phone_verified: bool
    preferred_language: Literal["en", "kn"]
    farm_name: str | None
    village: str | None
    taluk: str | None
    district: str | None
    state: str
    created_at: datetime
    updated_at: datetime


class ErrorResponse(BaseModel):
    """Standard error payload."""

    detail: str
