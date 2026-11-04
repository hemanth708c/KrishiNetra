"""Liveness and database-readiness endpoints."""

from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse


def create_health_router(database_probe: Callable[[], None]) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/health/live")
    def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/health/ready", response_model=None)
    def readiness() -> dict[str, str] | JSONResponse:
        try:
            database_probe()
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "database": "unavailable"},
            )
        return {"status": "ready", "database": "ok"}

    return router
