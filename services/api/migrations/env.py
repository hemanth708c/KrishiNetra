"""Alembic environment restricted to KrishiNetra's app schema."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, create_engine, pool

from krishinetra_api import models  # noqa: F401 - registers ORM models with Base.metadata
from krishinetra_api.asgi import normalize_database_url
from krishinetra_api.core.config import (
    MIGRATION_ROLE,
    DatabaseSettings,
    migration_database_url,
)
from krishinetra_api.db.alembic_filter import include_name
from krishinetra_api.db.base import Base
from krishinetra_api.db.migration_safety import (
    EXPECTED_DATABASE_ENV,
    MigrationSafetyError,
    run_guarded_migration,
    validate_expected_database_setting,
)
from krishinetra_api.security.prompts import secure_getpass

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    expected_database = os.environ.get(EXPECTED_DATABASE_ENV)
    if validate_expected_database_setting(expected_database):
        raise MigrationSafetyError(
            "Expected-database migration guard requires an online database connection."
        )
    settings = DatabaseSettings()
    url = URL.create(
        drivername="postgresql+psycopg",
        username=MIGRATION_ROLE,
        host=settings.host,
        port=settings.port,
        database=settings.name,
    )
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        version_table_schema="app",
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = DatabaseSettings()
    expected_database = os.environ.get(EXPECTED_DATABASE_ENV)
    validate_expected_database_setting(expected_database)
    explicit_url = os.environ.get("KRISHINETRA_MIGRATION_DATABASE_URL", "").strip()
    if explicit_url:
        url = normalize_database_url(explicit_url)
    else:
        password = secure_getpass("Password for krishinetra_migrator: ")
        url = migration_database_url(settings, password)
        del password
    connectable = create_engine(
        url,
        connect_args={"connect_timeout": settings.connect_timeout},
        poolclass=pool.NullPool,
        hide_parameters=True,
    )
    try:
        with connectable.connect() as connection:

            def configure_migrations() -> None:
                context.configure(
                    connection=connection,
                    target_metadata=target_metadata,
                    include_schemas=True,
                    include_name=include_name,
                    version_table_schema="app",
                    compare_type=True,
                )

            def execute_migrations() -> None:
                with context.begin_transaction():
                    context.run_migrations()

            run_guarded_migration(
                connection,
                expected_database,
                configure_migrations,
                execute_migrations,
            )
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
