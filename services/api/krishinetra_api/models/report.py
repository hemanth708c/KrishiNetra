"""Farmer-submitted crop disease and pest reports."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from geoalchemy2.elements import WKBElement, WKTElement
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    and_,
    text,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from krishinetra_api.db.base import Base, TimestampMixin
from krishinetra_api.models.crop import Crop, CropVariety

if TYPE_CHECKING:
    from krishinetra_api.models.prediction import Prediction
    from krishinetra_api.models.user import User


class Report(TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("submission_type IN ('disease', 'pest')", name="submission_type"),
        CheckConstraint(
            "status IN ('submitted', 'in_review', 'resolved', 'rejected')", name="status"
        ),
        ForeignKeyConstraint(
            ["crop_variety_id", "crop_id"],
            ["app.crop_varieties.id", "app.crop_varieties.crop_id"],
            name="fk_reports_variety_matches_crop",
            ondelete="RESTRICT",
        ),
        Index("ix_reports_submitted_by_user_id", "submitted_by_user_id"),
        Index("ix_reports_crop_created_at", "crop_id", "created_at"),
        Index("ix_reports_status_created_at", "status", "created_at"),
        Index("ix_reports_location_gist", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.users.id", ondelete="RESTRICT"), nullable=False
    )
    crop_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.crops.id", ondelete="RESTRICT"), nullable=False
    )
    crop_variety_id: Mapped[UUID | None] = mapped_column()
    submission_type: Mapped[str] = mapped_column(String(12), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="submitted")
    description: Mapped[str | None] = mapped_column(Text)
    image_storage_key: Mapped[str | None] = mapped_column(String(512))
    location: Mapped[WKBElement | WKTElement | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    submitted_by: Mapped[User] = relationship(
        back_populates="submitted_reports", foreign_keys=[submitted_by_user_id]
    )
    crop: Mapped[Crop] = relationship(back_populates="reports", foreign_keys=[crop_id])
    crop_variety: Mapped[CropVariety | None] = relationship(
        back_populates="reports",
        primaryjoin=lambda: and_(
            foreign(Report.crop_variety_id) == CropVariety.id,
            Report.crop_id == CropVariety.crop_id,
        ),
        foreign_keys=[crop_variety_id],
    )
    predictions: Mapped[list[Prediction]] = relationship(back_populates="report")
