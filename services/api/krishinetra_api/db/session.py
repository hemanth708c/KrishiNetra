"""SQLAlchemy session helpers."""

from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker


def make_database_probe(session_factory: sessionmaker[Session]) -> Callable[[], None]:
    def probe() -> None:
        with session_factory() as session:
            session.execute(text("SELECT 1"))

    return probe
