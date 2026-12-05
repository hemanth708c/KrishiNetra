"""FastAPI application factory."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from krishinetra_api.api.routes.auth import router as auth_router
from krishinetra_api.api.routes.crops import router as crops_router
from krishinetra_api.api.routes.farmers import router as farmers_router
from krishinetra_api.api.routes.geospatial import router as geospatial_router
from krishinetra_api.api.routes.health import create_health_router
from krishinetra_api.api.routes.insights import router as insights_router
from krishinetra_api.api.routes.predictions import router as predictions_router
from krishinetra_api.api.routes.reports import router as reports_router
from krishinetra_api.api.routes.weather import router as weather_router
from krishinetra_api.core.config import (
    AuthTokenSettings,
    ImageStorageSettings,
    ModelInferenceSettings,
    RateLimitConfigurationError,
    RuntimeSecuritySettings,
    WeatherSettings,
)
from krishinetra_api.security.rate_limit import (
    InMemoryRateLimiter,
    RateLimiter,
    TrustedIngressRateLimiter,
    validate_rate_limiter_configuration,
)
from krishinetra_api.services.inference import (
    CropDiseaseClassifier,
    load_classifier_from_settings,
)
from krishinetra_api.services.location import VerifiedCoordinateResolver
from krishinetra_api.services.severity import SeverityAssessor, UnavailableSeverityAssessor
from krishinetra_api.services.storage import ImageStorage, LocalImageStorage
from krishinetra_api.services.weather import OpenMeteoWeatherService, WeatherService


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
    disease_classifier: CropDiseaseClassifier | None = None,
    model_inference_settings: ModelInferenceSettings | None = None,
    severity_assessor: SeverityAssessor | None = None,
    weather_service: WeatherService | None = None,
    weather_settings: WeatherSettings | None = None,
    verified_coordinate_resolver: VerifiedCoordinateResolver | None = None,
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
    if disease_classifier is None and model_inference_settings is not None:
        disease_classifier = load_classifier_from_settings(model_inference_settings)
    if severity_assessor is None:
        severity_assessor = UnavailableSeverityAssessor()
    if weather_service is None:
        weather_service = OpenMeteoWeatherService(weather_settings or WeatherSettings())

    application = FastAPI(title="KrishiNetra API", version="0.1.0", lifespan=lifespan)
    if runtime_security_settings is not None and runtime_security_settings.cors_allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(runtime_security_settings.cors_allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )
    application.state.session_factory = session_factory
    application.state.auth_token_settings = auth_token_settings
    application.state.rate_limiter = rate_limiter
    application.state.image_storage = image_storage
    application.state.image_storage_settings = image_storage_settings
    application.state.disease_classifier = disease_classifier
    application.state.model_inference_settings = model_inference_settings
    application.state.severity_assessor = severity_assessor
    application.state.weather_service = weather_service
    application.state.weather_settings = weather_settings
    application.state.verified_coordinate_resolver = verified_coordinate_resolver
    application.include_router(create_health_router(database_probe))
    application.include_router(auth_router)
    application.include_router(farmers_router)
    application.include_router(crops_router)
    application.include_router(reports_router)
    application.include_router(predictions_router)
    application.include_router(weather_router)
    application.include_router(geospatial_router)
    application.include_router(insights_router)

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, __: RequestValidationError) -> JSONResponse:
        # Default validation errors can include submitted values such as passwords.
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    return application
