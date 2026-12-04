"""Authentication request and response models."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator


class _AuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegistrationRequest(_AuthRequest):
    display_name: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=150)]
    phone_number: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=40)]
    password: SecretStr = Field(min_length=12, max_length=1024)
    preferred_language: Literal["en", "kn"] = "en"

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Display name is required.")
        return normalized


class LoginRequest(_AuthRequest):
    phone_number: Annotated[str, StringConstraints(strict=True, max_length=40)]
    password: SecretStr = Field(max_length=1024)


class RegistrationResponse(BaseModel):
    message: Literal["Registration request received."] = "Registration request received."


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = 900


class CurrentUserResponse(BaseModel):
    user_id: UUID
    display_name: str
    phone_number: str | None
    phone_verified: bool
    preferred_language: Literal["en", "kn"]
    roles: list[Literal["farmer", "expert", "officer"]]
