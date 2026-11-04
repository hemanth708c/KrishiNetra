"""Non-secret database settings and role-specific SQLAlchemy URLs."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

RUNTIME_ROLE = "krishinetra_app"
MIGRATION_ROLE = "krishinetra_migrator"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KRISHINETRA_DB_", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 5432
    name: str = "krishinetra_dev"
    connect_timeout: int = 5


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
