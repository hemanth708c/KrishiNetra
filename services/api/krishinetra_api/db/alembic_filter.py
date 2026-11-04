"""Keep Alembic autogeneration scoped to the existing app schema."""

from collections.abc import Mapping


def include_name(
    name: str | None,
    type_: str,
    parent_names: Mapping[str, str],
) -> bool:
    if type_ == "schema":
        return name == "app"
    if type_ == "table":
        return parent_names.get("schema_name") == "app"
    return True
