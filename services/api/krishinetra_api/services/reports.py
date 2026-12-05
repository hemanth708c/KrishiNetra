"""Disease/pest reporting and private report image business logic."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from krishinetra_api.db.session import write_transaction
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.security.images import ValidatedImage, detect_image_content_type
from krishinetra_api.services.crops import validate_crop_selection
from krishinetra_api.services.storage import (
    ImageStorage,
    StoredObjectNotFound,
    generate_report_image_key,
)


class ReportNotFound(Exception):
    """Raised when a report does not exist or is not owned by the requesting farmer."""


class ReportImageAlreadyExists(Exception):
    """Raised when attempting to overwrite an already-uploaded report image."""


class ReportImageNotFound(Exception):
    """Raised when a report has no stored image."""


def create_report(
    session: Session,
    *,
    user_id: UUID,
    crop_id: UUID,
    crop_variety_id: UUID | None,
    submission_type: str,
    description: str | None,
) -> Report:
    """Create a disease or pest report owned strictly by the authenticated farmer."""
    crop, variety = validate_crop_selection(
        session, crop_id=crop_id, crop_variety_id=crop_variety_id
    )
    report = Report(
        id=uuid4(),
        submitted_by_user_id=user_id,
        crop_id=crop.id,
        crop_variety_id=variety.id if variety is not None else None,
        submission_type=submission_type,
        status="submitted",
        description=description,
        image_storage_key=None,
        submitted_at=datetime.now(UTC),
    )
    with write_transaction(session):
        session.add(report)
        session.flush()
    report.crop = crop
    report.crop_variety = variety
    return report


def list_farmer_reports(
    session: Session,
    *,
    user_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Report], int]:
    """Return reports belonging to user_id ordered newest-first with total count."""
    total = (
        session.scalar(
            select(func.count()).select_from(Report).where(Report.submitted_by_user_id == user_id)
        )
        or 0
    )
    items = list(
        session.scalars(
            select(Report)
            .options(selectinload(Report.crop), selectinload(Report.crop_variety))
            .where(Report.submitted_by_user_id == user_id)
            .order_by(Report.submitted_at.desc(), Report.created_at.desc(), Report.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return items, int(total)


def get_farmer_report(
    session: Session,
    *,
    report_id: UUID,
    user_id: UUID,
) -> Report:
    """Return a single report owned by user_id, or raise ReportNotFound."""
    report = session.scalar(
        select(Report)
        .options(selectinload(Report.crop), selectinload(Report.crop_variety))
        .where(Report.id == report_id, Report.submitted_by_user_id == user_id)
    )
    if report is None:
        raise ReportNotFound("Report not found.")
    return report


def attach_report_image(
    session: Session,
    *,
    storage: ImageStorage,
    report_id: UUID,
    user_id: UUID,
    validated_image: ValidatedImage,
    image_bytes: bytes,
) -> Report:
    """Store a validated image privately and link its key to an owned report."""
    report = get_farmer_report(session, report_id=report_id, user_id=user_id)
    if report.image_storage_key is not None:
        raise ReportImageAlreadyExists("Report already has an uploaded image.")

    storage_key = generate_report_image_key(report.id, validated_image.extension)
    storage.put_bytes(key=storage_key, data=image_bytes)
    try:
        with write_transaction(session):
            report.image_storage_key = storage_key
            session.flush()
    except Exception:
        try:
            storage.delete(key=storage_key)
        except Exception:
            pass
        raise
    return report


def get_farmer_report_image(
    session: Session,
    *,
    storage: ImageStorage,
    report_id: UUID,
    user_id: UUID,
) -> tuple[bytes, str]:
    """Verify report ownership and return private image bytes and canonical MIME type."""
    report = get_farmer_report(session, report_id=report_id, user_id=user_id)
    if report.image_storage_key is None:
        raise ReportImageNotFound("Report image not found.")
    try:
        data = storage.get_bytes(key=report.image_storage_key)
    except StoredObjectNotFound:
        raise ReportImageNotFound("Report image not found.") from None
    media_type = detect_image_content_type(data)
    return data, media_type


def update_report_crop(
    session: Session,
    *,
    report_id: UUID,
    user_id: UUID,
    crop_id: UUID,
) -> Report:
    """Update the crop on an owned report and clear stale predictions for re-screening."""
    report = get_farmer_report(session, report_id=report_id, user_id=user_id)
    crop, _ = validate_crop_selection(session, crop_id=crop_id, crop_variety_id=None)
    with write_transaction(session):
        report.crop_id = crop.id
        report.crop_variety_id = None
        session.execute(delete(Prediction).where(Prediction.report_id == report.id))
        session.flush()
    return get_farmer_report(session, report_id=report.id, user_id=user_id)
