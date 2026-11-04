from krishinetra_api.core.config import (
    DatabaseSettings,
    migration_database_url,
    runtime_database_url,
)


def test_role_specific_urls_use_expected_roles_and_hide_password() -> None:
    settings = DatabaseSettings()
    runtime_url = runtime_database_url(settings, "test-only-marker")
    migration_url = migration_database_url(settings, "test-only-marker")

    assert runtime_url.username == "krishinetra_app"
    assert migration_url.username == "krishinetra_migrator"
    assert runtime_url.database == "krishinetra_dev"
    assert "test-only-marker" not in repr(runtime_url)
    assert "test-only-marker" not in repr(migration_url)
