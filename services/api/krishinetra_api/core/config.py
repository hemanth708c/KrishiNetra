"""Non-secret database, auth, and storage settings."""

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

RUNTIME_ROLE = "krishinetra_app"
MIGRATION_ROLE = "krishinetra_migrator"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_DB_", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 5432
    name: str = "krishinetra_dev"
    connect_timeout: int = 5


class AuthTokenSettings(BaseSettings):
    """Explicit token-signing configuration; no development secret is provided."""

    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_AUTH_", extra="ignore")

    signing_secret: SecretStr
    issuer: str = "krishinetra-api"
    audience: str = "krishinetra-client"

    def __init__(self, **values: Any) -> None:
        try:
            super().__init__(**values)
        except ValidationError:
            # Pydantic's normal error string may include the rejected input value.
            raise AuthConfigurationError(
                "Authentication signing configuration is missing or invalid."
            ) from None

    @field_validator("signing_secret")
    @classmethod
    def validate_signing_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if not secret.strip() or len(secret.encode("utf-8")) < 32:
            raise ValueError("must contain at least 32 non-whitespace UTF-8 bytes")
        return value


class AuthConfigurationError(ValueError):
    """Safe, value-free error for missing or invalid authentication settings."""


class RuntimeSecurityConfigurationError(ValueError):
    """Safe error for missing or unsupported runtime security configuration."""


class RuntimeSecuritySettings(BaseSettings):
    """Deployment controls for selecting safe rate limiting and explicit CORS origins."""

    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_RUNTIME_", extra="ignore")

    environment: Literal["development", "production"]
    trusted_ingress_rate_limiting: bool = False
    cors_allowed_origins: Annotated[tuple[str, ...], NoDecode] = ()

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> tuple[str, ...]:
        if value is None or value == "":
            return ()
        if isinstance(value, str):
            return tuple(item.strip().rstrip("/") for item in value.split(",") if item.strip())
        if isinstance(value, (list, tuple)):
            return tuple(str(item).strip().rstrip("/") for item in value if str(item).strip())
        raise ValueError("Invalid CORS origins configuration.")

    def __init__(self, **values: Any) -> None:
        try:
            super().__init__(**values)
        except ValidationError:
            raise RuntimeSecurityConfigurationError(
                "Runtime environment configuration is missing or invalid."
            ) from None


class RateLimitConfigurationError(ValueError):
    """Raised when production rate limiting is not explicitly protected."""


class ImageStorageSettings(BaseSettings):
    """Configuration for private report image uploads and local development storage."""

    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_STORAGE_", extra="ignore")

    local_root: Path = Path("storage/private-uploads")
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1, le=20 * 1024 * 1024)


class ModelInferenceSettings(BaseSettings):
    """Configuration for loading trained crop disease classification artifacts."""

    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_MODEL_", extra="ignore")

    artifact_dir: Path | None = None
    weights_filename: str = "model.pt"
    metadata_filename: str = "metadata.json"
    confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    device: str = "auto"


class WeatherSettings(BaseSettings):
    """Configuration for Open-Meteo weather integration and response caching."""

    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_WEATHER_", extra="ignore")

    provider_base_url: str = "https://api.open-meteo.com/v1/forecast"
    connect_timeout_seconds: float = Field(default=3.0, gt=0.0, le=30.0)
    read_timeout_seconds: float = Field(default=5.0, gt=0.0, le=60.0)
    current_cache_ttl_seconds: int = Field(default=600, ge=0, le=86400)
    forecast_cache_ttl_seconds: int = Field(default=1800, ge=0, le=86400)
    max_cache_entries: int = Field(default=512, ge=1, le=10000)
    coordinate_precision_decimals: int = Field(default=2, ge=0, le=4)


def _database_url(settings: DatabaseSettings, username: str, password: str) -> URL:
    return URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host=settings.host,
        port=settings.port,
        database=settings.name,
    )


def runtime_database_url(settings: DatabaseSettings, password: str) -> URL:
    return _database_url(settings, RUNTIME_ROLE, password)


def migration_database_url(settings: DatabaseSettings, password: str) -> URL:
    return _database_url(settings, MIGRATION_ROLE, password)
