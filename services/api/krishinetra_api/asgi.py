"""Non-interactive ASGI entrypoint for production container / PaaS deployments."""

from __future__ import annotations

import os
from functools import lru_cache

from fastapi import FastAPI
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from krishinetra_api.core.config import (
    AuthTokenSettings,
    DatabaseSettings,
    ImageStorageSettings,
    ModelInferenceSettings,
    RuntimeSecurityConfigurationError,
    RuntimeSecuritySettings,
    WeatherSettings,
    runtime_database_url,
)
from krishinetra_api.db.session import make_database_probe
from krishinetra_api.main import create_app
from krishinetra_api.services.inference import load_classifier_from_settings
from krishinetra_api.services.storage import LocalImageStorage


def normalize_database_url(raw_url: str) -> URL:
    """Convert managed PostgreSQL URLs to SQLAlchemy psycopg3 format without logging secrets."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise RuntimeSecurityConfigurationError("Database connection URL is empty.")
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
    url = make_url(cleaned)
    if url.drivername != "postgresql+psycopg":
        url = url.set(drivername="postgresql+psycopg")
    return url


def _resolve_runtime_database_url() -> URL:
    raw_url = os.environ.get("KRISHINETRA_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if raw_url:
        return normalize_database_url(raw_url)
    password = os.environ.get("KRISHINETRA_DB_PASSWORD", "")
    if not password.strip():
        raise RuntimeSecurityConfigurationError(
            "Database configuration missing: set KRISHINETRA_DATABASE_URL or "
            "KRISHINETRA_DB_PASSWORD."
        )
    return runtime_database_url(DatabaseSettings(), password)


@lru_cache(maxsize=1)
def create_production_app() -> FastAPI:
    """Build the FastAPI application from environment variables without interactive prompts."""
    db_settings = DatabaseSettings()
    db_url = _resolve_runtime_database_url()
    runtime_security_settings = RuntimeSecuritySettings()
    auth_settings = AuthTokenSettings()
    storage_settings = ImageStorageSettings()
    model_settings = ModelInferenceSettings()
    weather_settings = WeatherSettings()

    engine = create_engine(
        db_url,
        connect_args={"connect_timeout": db_settings.connect_timeout},
        pool_pre_ping=True,
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    return create_app(
        make_database_probe(session_factory),
        shutdown_callback=engine.dispose,
        session_factory=session_factory,
        auth_token_settings=auth_settings,
        runtime_security_settings=runtime_security_settings,
        image_storage=LocalImageStorage(storage_settings.local_root),
        image_storage_settings=storage_settings,
        disease_classifier=load_classifier_from_settings(model_settings),
        model_inference_settings=model_settings,
        weather_settings=weather_settings,
    )
