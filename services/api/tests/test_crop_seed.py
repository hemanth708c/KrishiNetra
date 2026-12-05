"""Unit tests for the 14-crop catalogue and idempotent seed script."""

from __future__ import annotations

import json
from contextlib import nullcontext

import pytest
from ml.training.class_mapping import KAGGLE_38_CLASS_MAPPING
from sqlalchemy import URL

from krishinetra_api.db import seed_crops as seed_module
from krishinetra_api.db.seed_crops import (
    ALLOWED_APPLY_DATABASE,
    VERIFIED_CROP_CATALOGUE,
    VERIFIED_CROP_VARIETIES,
    main,
    seed_crops,
    validate_apply_connection_url,
    validate_apply_database,
    validate_crop_catalogue,
)
from krishinetra_api.models.crop import Crop


class _ScalarResult:
    def __init__(self, items: list[str]) -> None:
        self._items = items

    def all(self) -> list[str]:
        return list(self._items)


class FakeCropSession:
    """In-memory SQLAlchemy-like session for isolated seed unit tests."""

    def __init__(self) -> None:
        self.rows: dict[str, Crop] = {}
        self.flushed = 0

    def scalars(self, _statement: object) -> _ScalarResult:
        return _ScalarResult(list(self.rows.keys()))

    def add(self, obj: Crop) -> None:
        if obj.code in self.rows:
            raise AssertionError(f"Duplicate insert attempted for {obj.code!r}")
        self.rows[obj.code] = obj

    def flush(self) -> None:
        self.flushed += 1

    def in_transaction(self) -> bool:
        return False

    def begin(self) -> object:
        return nullcontext()

    def __enter__(self) -> FakeCropSession:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_verified_crop_catalogue_has_14_valid_crops() -> None:
    validated = validate_crop_catalogue(VERIFIED_CROP_CATALOGUE)
    assert len(validated) == 14
    codes = [spec.code for spec in validated]
    assert len(set(codes)) == 14
    for spec in validated:
        assert 1 <= len(spec.code) <= 40
        assert 1 <= len(spec.name_en) <= 120
        assert 1 <= len(spec.name_kn) <= 120
        assert spec.is_active is True
    assert VERIFIED_CROP_VARIETIES == ()


def test_all_38_kaggle_classes_map_to_verified_catalogue() -> None:
    assert len(KAGGLE_38_CLASS_MAPPING) == 38
    catalogue_codes = {spec.code for spec in VERIFIED_CROP_CATALOGUE}
    mapping_codes = {entry.crop_code for entry in KAGGLE_38_CLASS_MAPPING.values()}
    assert mapping_codes == catalogue_codes

    spider_mite = KAGGLE_38_CLASS_MAPPING["Tomato___Spider_mites Two-spotted_spider_mite"]
    assert spider_mite.crop_code == "tomato"
    assert spider_mite.class_label == "tomato__spider_mites_two_spotted_spider_mite"
    assert spider_mite.task == "pest"
    assert spider_mite.source_label == "Tomato___Spider_mites Two-spotted_spider_mite"

    citrus_greening = KAGGLE_38_CLASS_MAPPING["Orange___Haunglongbing_(Citrus_greening)"]
    assert citrus_greening.crop_code == "orange"
    assert citrus_greening.class_label == "orange__huanglongbing_citrus_greening"
    assert citrus_greening.source_label == "Orange___Haunglongbing_(Citrus_greening)"


def test_seed_crops_dry_run_inserts_nothing() -> None:
    session = FakeCropSession()
    summary = seed_crops(session, dry_run=True)

    assert summary.dry_run is True
    assert summary.total_catalog_crops == 14
    assert summary.total_varieties == 0
    assert len(summary.planned_codes) == 14
    assert summary.inserted_codes == ()
    assert summary.skipped_existing_codes == ()
    assert session.rows == {}
    assert session.flushed == 0


def test_seed_crops_apply_is_idempotent_and_skips_existing() -> None:
    session = FakeCropSession()

    first = seed_crops(session, dry_run=False, database_name="krishinetra_auth_test")
    assert first.dry_run is False
    assert first.database == "krishinetra_auth_test"
    assert len(first.inserted_codes) == 14
    assert first.skipped_existing_codes == ()
    assert len(session.rows) == 14
    assert session.flushed == 1

    second = seed_crops(session, dry_run=False, database_name="krishinetra_auth_test")
    assert second.dry_run is False
    assert second.planned_codes == ()
    assert second.inserted_codes == ()
    assert len(second.skipped_existing_codes) == 14
    assert len(session.rows) == 14
    assert session.flushed == 1


def test_seed_crops_handles_duplicate_input_specs() -> None:
    session = FakeCropSession()
    duplicate_specs = (*VERIFIED_CROP_CATALOGUE, VERIFIED_CROP_CATALOGUE[0])

    summary = seed_crops(session, dry_run=False, crops=duplicate_specs)
    assert summary.duplicate_input_codes == ("apple",)
    assert len(summary.inserted_codes) == 14
    assert len(session.rows) == 14


def test_seed_cli_dry_run_and_apply_guards(monkeypatch, capsys) -> None:
    def _unexpected_call(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("Dry-run or guarded CLI must not prompt or connect to DB.")

    monkeypatch.setattr(seed_module, "DatabaseSettings", _unexpected_call)
    monkeypatch.setattr(seed_module, "secure_getpass", _unexpected_call)
    monkeypatch.setattr(seed_module, "create_engine", _unexpected_call)
    monkeypatch.setattr(seed_module, "sessionmaker", _unexpected_call)

    exit_code = main([])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["total_catalog_crops"] == 14
    assert payload["total_varieties"] == 0
    assert len(payload["planned_codes"]) == 14

    assert main(["--apply"]) == 2
    assert main(["--apply", "--database", "krishinetra_dev"]) == 2
    assert main(["--apply", "--database", "krishinetra_test"]) == 2
    assert main(["--apply", "--database", "postgres"]) == 2
    assert main(["--apply", "--database", "unknown_db"]) == 2


def test_apply_database_validation_allows_only_krishinetra_auth_test(monkeypatch, capsys) -> None:
    assert validate_apply_database(ALLOWED_APPLY_DATABASE) == "krishinetra_auth_test"

    for invalid_db in (None, "", "krishinetra_dev", "krishinetra_test", "other_db", "postgres"):
        with pytest.raises(ValueError, match="krishinetra_auth_test"):
            validate_apply_database(invalid_db)

    fake_session = FakeCropSession()
    prompted: list[str] = []
    disposed: list[bool] = []

    class _FakeEngine:
        def dispose(self) -> None:
            disposed.append(True)

    monkeypatch.setattr(
        seed_module,
        "secure_getpass",
        lambda prompt: prompted.append(prompt) or "test-password",
    )
    monkeypatch.setattr(seed_module, "create_engine", lambda *_args, **_kwargs: _FakeEngine())
    monkeypatch.setattr(
        seed_module,
        "sessionmaker",
        lambda **_kwargs: lambda: fake_session,
    )

    exit_code = main(["--apply", "--database", "krishinetra_auth_test"])
    assert exit_code == 0
    assert len(prompted) == 1
    assert disposed == [True]
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is False
    assert payload["database"] == "krishinetra_auth_test"
    assert len(payload["inserted_codes"]) == 14


def test_apply_connection_url_validation_rejects_wrong_db_or_username(monkeypatch, capsys) -> None:
    secret = "super-secret-password-value"
    valid_url = URL.create(
        drivername="postgresql+psycopg",
        username="krishinetra_migrator",
        password=secret,
        host="127.0.0.1",
        port=5432,
        database="krishinetra_auth_test",
    )
    assert validate_apply_connection_url(valid_url) == valid_url

    wrong_db_url = valid_url.set(database="krishinetra_dev")
    with pytest.raises(ValueError, match="krishinetra_auth_test") as db_exc:
        validate_apply_connection_url(wrong_db_url)
    assert secret not in str(db_exc.value)

    wrong_user_url = valid_url.set(username="krishinetra_app")
    with pytest.raises(ValueError, match="krishinetra_migrator") as user_exc:
        validate_apply_connection_url(wrong_user_url)
    assert secret not in str(user_exc.value)

    def _unexpected_engine(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("create_engine must not be called for invalid connection URLs.")

    prompt_calls = 0

    def _mock_getpass(_prompt: str) -> str:
        nonlocal prompt_calls
        prompt_calls += 1
        return secret

    monkeypatch.setattr(seed_module, "secure_getpass", _mock_getpass)
    monkeypatch.setattr(seed_module, "create_engine", _unexpected_engine)

    monkeypatch.setattr(seed_module, "migration_database_url", lambda _s, _p: wrong_db_url)
    assert main(["--apply", "--database", "krishinetra_auth_test"]) == 2
    assert prompt_calls == 1
    err = capsys.readouterr().err
    assert "krishinetra_auth_test" in err
    assert secret not in err

    monkeypatch.setattr(seed_module, "migration_database_url", lambda _s, _p: wrong_user_url)
    assert main(["--apply", "--database", "krishinetra_auth_test"]) == 2
    assert prompt_calls == 2
    err = capsys.readouterr().err
    assert "krishinetra_migrator" in err
    assert secret not in err
