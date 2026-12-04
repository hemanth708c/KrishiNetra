"""Add nullable authentication state while preserving existing user rows."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_authentication_foundation"
down_revision: str | None = "0002_core_database_design"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=512), nullable=True),
        schema="app",
    )
    op.add_column(
        "users",
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        schema="app",
    )


def downgrade() -> None:
    """Destructive downgrade: permanently deletes authentication data.

    Dropping these columns permanently removes all password_hash and
    phone_verified_at values. Run only with an approved backup and explicit
    authorization.
    """
    op.drop_column("users", "phone_verified_at", schema="app")
    op.drop_column("users", "password_hash", schema="app")
