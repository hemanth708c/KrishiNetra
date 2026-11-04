import pytest

from krishinetra_api.db.alembic_filter import include_name


def test_app_schema_is_included() -> None:
    assert include_name("app", "schema", {})
    assert include_name("farmer_reports", "table", {"schema_name": "app"})


@pytest.mark.parametrize("schema", ["public", "topology", "tiger", None])
def test_non_app_schemas_are_excluded(schema: str | None) -> None:
    assert not include_name(schema, "schema", {})


@pytest.mark.parametrize("schema", ["public", "topology", "tiger", None])
def test_non_app_tables_are_excluded(schema: str | None) -> None:
    assert not include_name("spatial_ref_sys", "table", {"schema_name": schema})
