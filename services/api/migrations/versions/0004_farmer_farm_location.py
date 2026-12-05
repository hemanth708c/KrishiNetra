"""Add optional verified farm_latitude and farm_longitude to app.farmer_profiles."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_farmer_farm_location"
down_revision: str | None = "0003_authentication_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "farmer_profiles",
        sa.Column("farm_latitude", sa.Float(precision=53), nullable=True),
        schema="app",
    )
    op.add_column(
        "farmer_profiles",
        sa.Column("farm_longitude", sa.Float(precision=53), nullable=True),
        schema="app",
    )
    op.create_check_constraint(
        "ck_farmer_profiles_farm_latitude_range",
        "farmer_profiles",
        "farm_latitude IS NULL OR (farm_latitude >= -90.0 AND farm_latitude <= 90.0)",
        schema="app",
    )
    op.create_check_constraint(
        "ck_farmer_profiles_farm_longitude_range",
        "farmer_profiles",
        "farm_longitude IS NULL OR (farm_longitude >= -180.0 AND farm_longitude <= 180.0)",
        schema="app",
    )
    op.create_check_constraint(
        "ck_farmer_profiles_farm_coords_pair",
        "farmer_profiles",
        "(farm_latitude IS NULL) = (farm_longitude IS NULL)",
        schema="app",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_farmer_profiles_farm_coords_pair",
        "farmer_profiles",
        schema="app",
        type_="check",
    )
    op.drop_constraint(
        "ck_farmer_profiles_farm_longitude_range",
        "farmer_profiles",
        schema="app",
        type_="check",
    )
    op.drop_constraint(
        "ck_farmer_profiles_farm_latitude_range",
        "farmer_profiles",
        schema="app",
        type_="check",
    )
    op.drop_column("farmer_profiles", "farm_longitude", schema="app")
    op.drop_column("farmer_profiles", "farm_latitude", schema="app")
