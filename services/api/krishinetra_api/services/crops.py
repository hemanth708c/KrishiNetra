"""Crop catalogue and crop-variety selection business logic."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from krishinetra_api.models.crop import Crop, CropVariety


class CropNotFound(Exception):
    """Raised when a crop does not exist or is inactive."""


class InvalidCropSelection(Exception):
    """Raised when a crop variety is missing, inactive, or does not belong to the crop."""


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_active_crops(
    session: Session,
    *,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Crop], int]:
    """Return active crops matching optional search query along with total count."""
    filters = [Crop.is_active.is_(True)]
    if query is not None:
        cleaned = query.strip()
        if cleaned:
            pattern = f"%{_escape_like(cleaned)}%"
            filters.append(
                or_(
                    Crop.name_en.ilike(pattern, escape="\\"),
                    Crop.name_kn.ilike(pattern, escape="\\"),
                    Crop.code.ilike(pattern, escape="\\"),
                )
            )

    total = session.scalar(select(func.count()).select_from(Crop).where(*filters)) or 0
    items = list(
        session.scalars(
            select(Crop)
            .where(*filters)
            .order_by(Crop.name_en.asc(), Crop.code.asc(), Crop.id.asc())
            .limit(limit)
            .offset(offset)
        )
    )
    return items, int(total)


def get_active_crop(session: Session, *, crop_id: UUID) -> Crop:
    """Return an active crop by ID or raise CropNotFound."""
    crop = session.scalar(select(Crop).where(Crop.id == crop_id, Crop.is_active.is_(True)))
    if crop is None:
        raise CropNotFound("Crop not found.")
    return crop


def list_active_crop_varieties(
    session: Session,
    *,
    crop_id: UUID,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[CropVariety], int]:
    """Return active varieties belonging to an active parent crop."""
    crop = get_active_crop(session, crop_id=crop_id)
    filters = [CropVariety.crop_id == crop.id, CropVariety.is_active.is_(True)]
    if query is not None:
        cleaned = query.strip()
        if cleaned:
            pattern = f"%{_escape_like(cleaned)}%"
            filters.append(
                or_(
                    CropVariety.name_en.ilike(pattern, escape="\\"),
                    CropVariety.name_kn.ilike(pattern, escape="\\"),
                    CropVariety.code.ilike(pattern, escape="\\"),
                )
            )

    total = session.scalar(select(func.count()).select_from(CropVariety).where(*filters)) or 0
    items = list(
        session.scalars(
            select(CropVariety)
            .where(*filters)
            .order_by(CropVariety.name_en.asc(), CropVariety.code.asc(), CropVariety.id.asc())
            .limit(limit)
            .offset(offset)
        )
    )
    return items, int(total)


def validate_crop_selection(
    session: Session,
    *,
    crop_id: UUID,
    crop_variety_id: UUID | None = None,
) -> tuple[Crop, CropVariety | None]:
    """Verify active crop and ensure any selected variety is active and belongs to it."""
    crop = get_active_crop(session, crop_id=crop_id)
    if crop_variety_id is None:
        return crop, None

    variety = session.scalar(
        select(CropVariety).where(
            CropVariety.id == crop_variety_id,
            CropVariety.crop_id == crop.id,
            CropVariety.is_active.is_(True),
        )
    )
    if variety is None:
        raise InvalidCropSelection(
            "Selected crop variety is unavailable or does not belong to the selected crop."
        )
    return crop, variety
