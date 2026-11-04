"""FastAPI application factory."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from krishinetra_api.api.routes.health import create_health_router


def create_app(
    database_probe: Callable[[], None],
    shutdown_callback: Callable[[], None] | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if shutdown_callback is not None:
                shutdown_callback()

    application = FastAPI(title="KrishiNetra API", version="0.1.0", lifespan=lifespan)
    application.include_router(create_health_router(database_probe))
    return application
