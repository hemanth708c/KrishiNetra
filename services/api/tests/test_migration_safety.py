import pytest

from krishinetra_api.db.migration_safety import (
    APPROVED_MIGRATION_DATABASE,
    APPROVED_MIGRATION_DATABASES,
    AUTH_MIGRATION_DATABASE,
    MigrationSafetyError,
    run_guarded_migration,
    validate_expected_database_setting,
    validate_migration_safety_state,
)

EXPECTED_DATABASE = APPROVED_MIGRATION_DATABASE


@pytest.fixture
def valid_state() -> dict[str, object]:
    return {
        "database_name": EXPECTED_DATABASE,
        "role_name": "krishinetra_migrator",
        "transaction_read_only": "off",
        "postgis_installed": True,
        "postgis_version": "3.6.2",
        "public_geography_exists": True,
        "unqualified_geography_exists": True,
        "unqualified_geography_matches": True,
        "geography_usage": True,
    }


def test_accepts_verified_migration_target(valid_state: dict[str, object]) -> None:
    validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_accepts_verified_auth_migration_target(valid_state: dict[str, object]) -> None:
    valid_state["database_name"] = AUTH_MIGRATION_DATABASE
    validate_migration_safety_state(valid_state, AUTH_MIGRATION_DATABASE)


@pytest.mark.parametrize("database", sorted(APPROVED_MIGRATION_DATABASES))
def test_accepts_exact_approved_expected_databases(database: str) -> None:
    assert validate_expected_database_setting(database)


@pytest.mark.parametrize(
    "database",
    ["krishinetra_dev", "another_database", "krishinetra_auth_test_copy"],
)
def test_rejects_unapproved_expected_database(database: str) -> None:
    with pytest.raises(
        MigrationSafetyError, match="only explicitly approved test databases"
    ) as error:
        validate_expected_database_setting(database)

    assert database not in str(error.value)


@pytest.mark.parametrize("database", ["", " ", "\t"])
def test_rejects_blank_expected_database(database: str) -> None:
    with pytest.raises(MigrationSafetyError, match="only explicitly approved test databases"):
        validate_expected_database_setting(database)


def test_absent_expected_database_keeps_optional_guard_disabled() -> None:
    assert not validate_expected_database_setting(None)


def test_rejects_wrong_database_without_echoing_target(valid_state: dict[str, object]) -> None:
    valid_state["database_name"] = "krishinetra_dev"

    with pytest.raises(MigrationSafetyError, match="expected database") as error:
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)

    assert "krishinetra_dev" not in str(error.value)


def test_rejects_wrong_role(valid_state: dict[str, object]) -> None:
    valid_state["role_name"] = "postgres"

    with pytest.raises(MigrationSafetyError, match="krishinetra_migrator"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_read_only_connection(valid_state: dict[str, object]) -> None:
    valid_state["transaction_read_only"] = "on"

    with pytest.raises(MigrationSafetyError, match="not writable"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_missing_postgis(valid_state: dict[str, object]) -> None:
    valid_state["postgis_installed"] = False

    with pytest.raises(MigrationSafetyError, match="extension is not installed"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_wrong_postgis_version(valid_state: dict[str, object]) -> None:
    valid_state["postgis_version"] = "3.6.1"

    with pytest.raises(MigrationSafetyError, match="version does not match"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_missing_public_geography(valid_state: dict[str, object]) -> None:
    valid_state["public_geography_exists"] = False

    with pytest.raises(MigrationSafetyError, match="public.geography type is unavailable"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_unqualified_geography_not_resolving_to_public(
    valid_state: dict[str, object],
) -> None:
    valid_state["unqualified_geography_matches"] = False

    with pytest.raises(MigrationSafetyError, match="does not resolve to public.geography"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_missing_geography_usage(valid_state: dict[str, object]) -> None:
    valid_state["geography_usage"] = False

    with pytest.raises(MigrationSafetyError, match="lacks USAGE"):
        validate_migration_safety_state(valid_state, EXPECTED_DATABASE)


def test_rejects_empty_expected_database_without_echoing_input(
    valid_state: dict[str, object],
) -> None:
    with pytest.raises(MigrationSafetyError, match="only explicitly approved test databases"):
        validate_migration_safety_state(valid_state, " ")


def test_env_orchestration_checks_guard_before_configure_and_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import krishinetra_api.db.migration_safety as safety

    events: list[str] = []

    def verify(connection: object, expected_database: str) -> None:
        events.append("guard")

    monkeypatch.setattr(safety, "verify_expected_migration_target", verify)
    safety.run_guarded_migration(
        object(),
        EXPECTED_DATABASE,
        lambda: events.append("configure"),
        lambda: events.append("run"),
    )

    assert events == ["guard", "configure", "run"]


def test_env_orchestration_skips_guard_when_variable_is_absent() -> None:
    events: list[str] = []
    run_guarded_migration(
        object(),
        None,
        lambda: events.append("configure"),
        lambda: events.append("run"),
    )

    assert events == ["configure", "run"]


def test_guard_failure_stops_configuration_and_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import krishinetra_api.db.migration_safety as safety

    events: list[str] = []

    def fail_guard(connection: object, expected_database: str) -> None:
        events.append("guard")
        raise MigrationSafetyError("safe failure")

    monkeypatch.setattr(safety, "verify_expected_migration_target", fail_guard)

    with pytest.raises(MigrationSafetyError, match="safe failure"):
        safety.run_guarded_migration(
            object(),
            EXPECTED_DATABASE,
            lambda: events.append("configure"),
            lambda: events.append("run"),
        )

    assert events == ["guard"]
