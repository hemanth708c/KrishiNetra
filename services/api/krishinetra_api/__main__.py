"""Interactive local launcher; prompts for the runtime role password without echo."""

import uvicorn
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from krishinetra_api.core.config import (
    AuthTokenSettings,
    DatabaseSettings,
    ImageStorageSettings,
    ModelInferenceSettings,
    RuntimeSecuritySettings,
    WeatherSettings,
    runtime_database_url,
)
from krishinetra_api.db.session import make_database_probe
from krishinetra_api.main import create_app
from krishinetra_api.security.prompts import secure_getpass
from krishinetra_api.security.rate_limit import (
    InMemoryRateLimiter,
    validate_rate_limiter_configuration,
)
from krishinetra_api.services.inference import load_classifier_from_settings
from krishinetra_api.services.storage import LocalImageStorage


def run() -> None:
    auth_settings = AuthTokenSettings()
    runtime_security_settings = RuntimeSecuritySettings()
    storage_settings = ImageStorageSettings()
    model_settings = ModelInferenceSettings()
    weather_settings = WeatherSettings()
    rate_limiter = InMemoryRateLimiter()
    validate_rate_limiter_configuration(runtime_security_settings, rate_limiter)
    settings = DatabaseSettings()
    password = secure_getpass("Password for krishinetra_app: ")
    database_url = runtime_database_url(settings, password)
    del password
    engine = create_engine(
        database_url,
        connect_args={"connect_timeout": settings.connect_timeout},
        hide_parameters=True,
        pool_pre_ping=True,
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    application = create_app(
        make_database_probe(session_factory),
        shutdown_callback=engine.dispose,
        session_factory=session_factory,
        auth_token_settings=auth_settings,
        rate_limiter=rate_limiter,
        runtime_security_settings=runtime_security_settings,
        image_storage=LocalImageStorage(storage_settings.local_root),
        image_storage_settings=storage_settings,
        disease_classifier=load_classifier_from_settings(model_settings),
        model_inference_settings=model_settings,
        weather_settings=weather_settings,
    )
    uvicorn.run(application, host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    load_dotenv(override=False)
    run()
