"""Farmer-specific profile data."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from krishinetra_api.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from krishinetra_api.models.user import User


class FarmerProfile(TimestampMixin, Base):
    __tablename__ = "farmer_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_farmer_profiles_user_id"),
        CheckConstraint(
            "farm_latitude IS NULL OR (farm_latitude >= -90.0 AND farm_latitude <= 90.0)",
            name="ck_farmer_profiles_farm_latitude_range",
        ),
        CheckConstraint(
            "farm_longitude IS NULL OR (farm_longitude >= -180.0 AND farm_longitude <= 180.0)",
            name="ck_farmer_profiles_farm_longitude_range",
        ),
        CheckConstraint(
            "(farm_latitude IS NULL) = (farm_longitude IS NULL)",
            name="ck_farmer_profiles_farm_coords_pair",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.users.id", ondelete="RESTRICT"), nullable=False
    )
    farm_name: Mapped[str | None] = mapped_column(String(160))
    village: Mapped[str | None] = mapped_column(String(120))
    taluk: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(80), nullable=False, server_default="Karnataka")
    farm_latitude: Mapped[float | None] = mapped_column(Float(precision=53))
    farm_longitude: Mapped[float | None] = mapped_column(Float(precision=53))

    user: Mapped[User] = relationship(back_populates="farmer_profile")
