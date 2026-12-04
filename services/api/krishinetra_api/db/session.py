"""SQLAlchemy session helpers."""

from collections.abc import Callable, Generator

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a request-scoped database session from the application factory."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")
    with session_factory() as session:
        yield session


def make_database_probe(session_factory: sessionmaker[Session]) -> Callable[[], None]:
    def probe() -> None:
        with session_factory() as session:
            session.execute(text("SELECT 1"))

    return probe
