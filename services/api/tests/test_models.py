import pytest
from sqlalchemy import DateTime, Numeric, Uuid
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers

pytest.importorskip("geoalchemy2")

from krishinetra_api import models
from krishinetra_api.db.base import Base
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report


def test_all_domain_models_are_registered_in_app_schema() -> None:
    configure_mappers()

    expected = {
        "users",
        "role_assignments",
        "farmer_profiles",
        "crops",
        "crop_varieties",
        "reports",
        "predictions",
    }
    assert set(Base.metadata.tables) == {f"app.{table}" for table in expected}
    assert len(models.__all__) == 8


def test_primary_keys_use_postgresql_uuid_and_timestamps_are_timezone_aware() -> None:
    for table in Base.metadata.tables.values():
        assert table.c.id.primary_key
        uuid_columns = [column for column in table.columns if isinstance(column.type, Uuid)]
        assert table.c.id in uuid_columns
        for column in uuid_columns:
            assert column.type.native_uuid
            assert column.type.as_uuid
            assert column.type.compile(dialect=postgresql.dialect()) == "UUID"
        for column in table.columns:
            if column.name in {"created_at", "updated_at", "submitted_at", "revoked_at"}:
                if column.name == "revoked_at" and column.nullable:
                    assert isinstance(column.type, DateTime)
                    assert column.type.timezone
                    continue
                if column.name == "submitted_at" or column.name.endswith("_at"):
                    assert isinstance(column.type, DateTime)
                    assert column.type.timezone


def test_report_location_uses_wgs84_geography_and_named_gist_index() -> None:
    location = Report.__table__.c.location
    assert location.type.name == "geography"
    assert location.type.geometry_type == "POINT"
    assert location.type.srid == 4326
    assert not location.type.spatial_index  # Migration creates this index explicitly.
    assert any(index.name == "ix_reports_location_gist" for index in Report.__table__.indexes)


def test_prediction_confidence_is_fixed_precision() -> None:
    assert isinstance(Prediction.__table__.c.confidence.type, Numeric)
    assert Prediction.__table__.c.confidence.type.precision == 5
    assert Prediction.__table__.c.confidence.type.scale == 4


def test_database_constraints_and_relationships_are_declared() -> None:
    assert {constraint.name for constraint in Report.__table__.constraints} >= {
        "fk_reports_variety_matches_crop",
        "ck_reports_submission_type",
        "ck_reports_status",
    }
    assert {constraint.name for constraint in Prediction.__table__.constraints} >= {
        "ck_predictions_confidence_range",
        "ck_predictions_completed_has_result",
        "uq_predictions_model_run",
    }
    assert models.User.submitted_reports.property.back_populates == "submitted_by"
    assert models.Report.predictions.property.back_populates == "report"
