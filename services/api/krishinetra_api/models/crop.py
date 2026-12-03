"""Crop catalog and varieties."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression

from krishinetra_api.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from krishinetra_api.models.report import Report


class Crop(TimestampMixin, Base):
    __tablename__ = "crops"
    __table_args__ = (
        UniqueConstraint("code", name="uq_crops_code"),
        CheckConstraint("length(code) > 0", name="code_nonempty"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=expression.true()
    )

    varieties: Mapped[list[CropVariety]] = relationship(back_populates="crop")
    reports: Mapped[list[Report]] = relationship(
        back_populates="crop", foreign_keys="Report.crop_id"
    )


class CropVariety(TimestampMixin, Base):
    __tablename__ = "crop_varieties"
    __table_args__ = (
        UniqueConstraint("crop_id", "code", name="uq_crop_varieties_crop_id_code"),
        # Referenced by Report's composite FK to ensure its variety belongs to its crop.
        UniqueConstraint("id", "crop_id", name="uq_crop_varieties_id_crop_id"),
        CheckConstraint("length(code) > 0", name="code_nonempty"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    crop_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.crops.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=expression.true()
    )

    crop: Mapped[Crop] = relationship(back_populates="varieties")
    reports: Mapped[list[Report]] = relationship(
        back_populates="crop_variety",
        primaryjoin=(
            "and_(Report.crop_variety_id == CropVariety.id, Report.crop_id == CropVariety.crop_id)"
        ),
        foreign_keys="Report.crop_variety_id",
    )
