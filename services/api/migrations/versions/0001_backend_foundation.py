"""Establish the initial KrishiNetra backend revision without app tables."""

revision = "0001_backend_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """No domain tables yet; Alembic tracks this revision in schema app."""


def downgrade() -> None:
    """The baseline revision creates no application objects."""
