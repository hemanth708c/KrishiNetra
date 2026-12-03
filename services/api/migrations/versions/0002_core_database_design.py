"""Create KrishiNetra's initial domain tables in the existing app schema."""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_core_database_design"
down_revision: str | None = "0001_backend_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("preferred_language", sa.String(length=2), server_default="en", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "preferred_language IN ('en', 'kn')", name="ck_users_preferred_language"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("phone_number", name="uq_users_phone_number"),
        schema="app",
    )
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        schema="app",
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    op.create_table(
        "role_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("assigned_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "role IN ('farmer', 'expert', 'officer')", name="ck_role_assignments_role"
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["app.users.id"],
            name="fk_role_assignments_assigned_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.users.id"],
            name="fk_role_assignments_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_role_assignments"),
        schema="app",
    )
    op.create_index("ix_role_assignments_user_id", "role_assignments", ["user_id"], schema="app")
    op.create_index(
        "uq_role_assignments_active_user_role",
        "role_assignments",
        ["user_id", "role"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "farmer_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_name", sa.String(length=160), nullable=True),
        sa.Column("village", sa.String(length=120), nullable=True),
        sa.Column("taluk", sa.String(length=120), nullable=True),
        sa.Column("district", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=80), server_default="Karnataka", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.users.id"],
            name="fk_farmer_profiles_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_farmer_profiles"),
        sa.UniqueConstraint("user_id", name="uq_farmer_profiles_user_id"),
        schema="app",
    )

    op.create_table(
        "crops",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("name_kn", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(code) > 0", name="ck_crops_code_nonempty"),
        sa.PrimaryKeyConstraint("id", name="pk_crops"),
        sa.UniqueConstraint("code", name="uq_crops_code"),
        schema="app",
    )

    op.create_table(
        "crop_varieties",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("crop_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("name_kn", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(code) > 0", name="ck_crop_varieties_code_nonempty"),
        sa.ForeignKeyConstraint(
            ["crop_id"],
            ["app.crops.id"],
            name="fk_crop_varieties_crop_id_crops",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_crop_varieties"),
        sa.UniqueConstraint("crop_id", "code", name="uq_crop_varieties_crop_id_code"),
        sa.UniqueConstraint("id", "crop_id", name="uq_crop_varieties_id_crop_id"),
        schema="app",
    )

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("crop_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("crop_variety_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("submission_type", sa.String(length=12), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="submitted", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_storage_key", sa.String(length=512), nullable=True),
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "submission_type IN ('disease', 'pest')", name="ck_reports_submission_type"
        ),
        sa.CheckConstraint(
            "status IN ('submitted', 'in_review', 'resolved', 'rejected')", name="ck_reports_status"
        ),
        sa.ForeignKeyConstraint(
            ["crop_id"], ["app.crops.id"], name="fk_reports_crop_id_crops", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["app.users.id"],
            name="fk_reports_submitted_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["crop_variety_id", "crop_id"],
            ["app.crop_varieties.id", "app.crop_varieties.crop_id"],
            name="fk_reports_variety_matches_crop",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
        schema="app",
    )
    op.create_index(
        "ix_reports_submitted_by_user_id", "reports", ["submitted_by_user_id"], schema="app"
    )
    op.create_index(
        "ix_reports_crop_created_at", "reports", ["crop_id", "created_at"], schema="app"
    )
    op.create_index(
        "ix_reports_status_created_at", "reports", ["status", "created_at"], schema="app"
    )
    op.create_index(
        "ix_reports_location_gist", "reports", ["location"], schema="app", postgresql_using="gist"
    )

    op.create_table(
        "predictions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task", sa.String(length=12), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("class_label", sa.String(length=120), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("result_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("task IN ('disease', 'pest')", name="ck_predictions_task"),
        sa.CheckConstraint("status IN ('completed', 'failed')", name="ck_predictions_status"),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_predictions_confidence_range",
        ),
        sa.CheckConstraint(
            "status != 'completed' OR (class_label IS NOT NULL AND confidence IS NOT NULL)",
            name="ck_predictions_completed_has_result",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["app.reports.id"],
            name="fk_predictions_report_id_reports",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_predictions"),
        sa.UniqueConstraint(
            "report_id", "task", "model_name", "model_version", name="uq_predictions_model_run"
        ),
        schema="app",
    )
    op.create_index(
        "ix_predictions_report_created_at", "predictions", ["report_id", "created_at"], schema="app"
    )


def downgrade() -> None:
    op.drop_index("ix_predictions_report_created_at", table_name="predictions", schema="app")
    op.drop_table("predictions", schema="app")
    op.drop_index("ix_reports_location_gist", table_name="reports", schema="app")
    op.drop_index("ix_reports_status_created_at", table_name="reports", schema="app")
    op.drop_index("ix_reports_crop_created_at", table_name="reports", schema="app")
    op.drop_index("ix_reports_submitted_by_user_id", table_name="reports", schema="app")
    op.drop_table("reports", schema="app")
    op.drop_table("crop_varieties", schema="app")
    op.drop_table("crops", schema="app")
    op.drop_table("farmer_profiles", schema="app")
    op.drop_index(
        "uq_role_assignments_active_user_role", table_name="role_assignments", schema="app"
    )
    op.drop_index("ix_role_assignments_user_id", table_name="role_assignments", schema="app")
    op.drop_table("role_assignments", schema="app")
    op.drop_index("uq_users_email_lower", table_name="users", schema="app")
    op.drop_table("users", schema="app")
