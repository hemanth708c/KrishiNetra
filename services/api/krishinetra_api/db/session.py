"""SQLAlchemy session helpers."""

from collections.abc import Callable, Generator
from contextlib import contextmanager

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def write_transaction(session: Session) -> Generator[None, None, None]:
    """Commit/rollback cleanly whether or not a read query already autobegan a transaction."""
    in_tx = getattr(session, "in_transaction", None)
    if callable(in_tx) and in_tx():
        try:
            yield
            session.commit()
        except Exception:
            session.rollback()
            raise
    else:
        with session.begin():
            yield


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
