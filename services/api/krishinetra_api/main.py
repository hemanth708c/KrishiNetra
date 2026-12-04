"""FastAPI application factory."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from krishinetra_api.api.routes.auth import router as auth_router
from krishinetra_api.api.routes.crops import router as crops_router
from krishinetra_api.api.routes.farmers import router as farmers_router
from krishinetra_api.api.routes.health import create_health_router
from krishinetra_api.api.routes.reports import router as reports_router
from krishinetra_api.core.config import (
    AuthTokenSettings,
    ImageStorageSettings,
    RateLimitConfigurationError,
    RuntimeSecuritySettings,
)
from krishinetra_api.security.rate_limit import (
    InMemoryRateLimiter,
    RateLimiter,
    TrustedIngressRateLimiter,
    validate_rate_limiter_configuration,
)
from krishinetra_api.services.storage import ImageStorage, LocalImageStorage


def create_app(
    database_probe: Callable[[], None],
    shutdown_callback: Callable[[], None] | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    auth_token_settings: AuthTokenSettings | None = None,
    rate_limiter: RateLimiter | None = None,
    runtime_security_settings: RuntimeSecuritySettings | None = None,
    image_storage: ImageStorage | None = None,
    image_storage_settings: ImageStorageSettings | None = None,
) -> FastAPI:
    if runtime_security_settings is None and isinstance(rate_limiter, InMemoryRateLimiter):
        raise RateLimitConfigurationError(
            "Using the in-memory limiter requires an explicit runtime environment setting."
        )
    if runtime_security_settings is not None:
        validate_rate_limiter_configuration(runtime_security_settings, rate_limiter)
        if (
            rate_limiter is None
            and runtime_security_settings.environment == "production"
            and runtime_security_settings.trusted_ingress_rate_limiting
        ):
            rate_limiter = TrustedIngressRateLimiter()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if shutdown_callback is not None:
                shutdown_callback()

    if image_storage is None and image_storage_settings is not None:
        image_storage = LocalImageStorage(image_storage_settings.local_root)

    application = FastAPI(title="KrishiNetra API", version="0.1.0", lifespan=lifespan)
    application.state.session_factory = session_factory
    application.state.auth_token_settings = auth_token_settings
    application.state.rate_limiter = rate_limiter
    application.state.image_storage = image_storage
    application.state.image_storage_settings = image_storage_settings
    application.include_router(create_health_router(database_probe))
    application.include_router(auth_router)
    application.include_router(farmers_router)
    application.include_router(crops_router)
    application.include_router(reports_router)

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, __: RequestValidationError) -> JSONResponse:
        # Default validation errors can include submitted values such as passwords.
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    return application
