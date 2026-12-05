"""Authenticated farmer disease/pest reporting and secure image endpoints."""

from __future__ import annotations

from email.parser import BytesParser
from email.policy import default as default_email_policy
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.api.schemas.report import (
    ReportCreateRequest,
    ReportCropUpdateRequest,
    ReportImageUploadResponse,
    ReportListResponse,
    ReportResponse,
)
from krishinetra_api.core.config import ImageStorageSettings
from krishinetra_api.db.session import get_db
from krishinetra_api.models.report import Report
from krishinetra_api.models.user import User
from krishinetra_api.security.images import (
    ALLOWED_IMAGE_TYPES,
    ImageTooLargeError,
    InvalidImageError,
    UnsupportedImageMediaTypeError,
    normalize_media_type,
    validate_image_upload,
)
from krishinetra_api.services.crops import CropNotFound, InvalidCropSelection
from krishinetra_api.services.reports import (
    ReportImageAlreadyExists,
    ReportImageNotFound,
    ReportNotFound,
    attach_report_image,
    create_report,
    get_farmer_report,
    get_farmer_report_image,
    list_farmer_reports,
    update_report_crop,
)
from krishinetra_api.services.storage import ImageStorage, StorageError

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

_MULTIPART_OVERHEAD_BYTES = 64 * 1024
_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


def _to_report_response(report: Report) -> ReportResponse:
    crop = getattr(report, "crop", None)
    variety = getattr(report, "crop_variety", None)
    return ReportResponse(
        id=report.id,
        crop_id=report.crop_id,
        crop_code=crop.code if crop is not None else None,
        crop_name_en=crop.name_en if crop is not None else None,
        crop_name_kn=crop.name_kn if crop is not None else None,
        crop_variety_id=report.crop_variety_id,
        crop_variety_code=variety.code if variety is not None else None,
        crop_variety_name_en=variety.name_en if variety is not None else None,
        crop_variety_name_kn=variety.name_kn if variety is not None else None,
        submission_type=report.submission_type,  # type: ignore[arg-type]
        status=report.status,  # type: ignore[arg-type]
        description=report.description,
        has_image=report.image_storage_key is not None,
        submitted_at=report.submitted_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _get_storage(request: Request) -> ImageStorage:
    storage = getattr(request.app.state, "image_storage", None)
    if storage is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image storage unavailable.",
        )
    return storage


def _get_storage_settings(request: Request) -> ImageStorageSettings:
    settings = getattr(request.app.state, "image_storage_settings", None)
    if settings is None:
        return ImageStorageSettings()
    return settings


def _validate_client_filename(filename: str | None) -> None:
    if filename is None:
        return
    if "\x00" in filename or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid upload filename.",
        )


def _extract_upload_payload(
    *,
    raw_content_type: str,
    raw_body: bytes,
    x_filename: str | None,
) -> tuple[bytes, str]:
    media_type = normalize_media_type(raw_content_type)
    if media_type == "multipart/form-data":
        if not raw_content_type or "boundary=" not in raw_content_type.casefold():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid multipart upload.",
            )
        try:
            header_bytes = f"Content-Type: {raw_content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode(
                "latin-1"
            )
        except UnicodeEncodeError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid multipart header.",
            ) from None

        message = BytesParser(policy=default_email_policy).parsebytes(header_bytes + raw_body)
        if not message.is_multipart():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid multipart upload.",
            )
        parts = message.get_payload()
        if not isinstance(parts, list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid multipart upload.",
            )
        file_parts = []
        for part in parts:
            field_name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if filename is not None or field_name in {"file", "image"}:
                file_parts.append(part)

        if len(file_parts) != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Upload exactly one image file.",
            )

        part = file_parts[0]
        _validate_client_filename(part.get_filename())
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid image upload payload.",
            )
        part_mime = part.get_content_type()
        return payload, part_mime

    if media_type in ALLOWED_IMAGE_TYPES:
        _validate_client_filename(x_filename)
        return raw_body, media_type

    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="Unsupported media type. Upload JPEG, PNG, or WebP.",
    )


async def _read_bounded_body(request: Request, max_bytes: int) -> bytes:
    content_length_header = request.headers.get("content-length")
    if content_length_header is not None:
        try:
            content_length = int(content_length_header)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid request.",
            ) from None
        if content_length > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Uploaded image exceeds the maximum allowed size.",
            )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Uploaded image exceeds the maximum allowed size.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a crop disease or pest report",
    description="Create a new crop disease or pest report owned by the authenticated farmer.",
    responses={
        **_AUTH_RESPONSES,
        422: {"model": ErrorResponse, "description": "Invalid crop/variety or request payload."},
        503: {"model": ErrorResponse, "description": "Service temporarily unavailable."},
    },
)
def submit_report(
    payload: ReportCreateRequest,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> ReportResponse:
    try:
        report = create_report(
            session,
            user_id=user.id,
            crop_id=payload.crop_id,
            crop_variety_id=payload.crop_variety_id,
            submission_type=payload.submission_type,
            description=payload.description,
        )
    except (CropNotFound, InvalidCropSelection) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Report submission temporarily unavailable.",
        ) from None
    return _to_report_response(report)


@router.get(
    "",
    response_model=ReportListResponse,
    summary="List my submitted reports",
    description="Return paginated reports owned by the authenticated farmer, newest first.",
    responses={
        **_AUTH_RESPONSES,
        503: {"model": ErrorResponse, "description": "Service temporarily unavailable."},
    },
)
def list_my_reports(
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Maximum items to return.")] = 20,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip.")] = 0,
) -> ReportListResponse:
    try:
        reports, total = list_farmer_reports(session, user_id=user.id, limit=limit, offset=offset)
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reports temporarily unavailable.",
        ) from None
    return ReportListResponse(
        items=[_to_report_response(report) for report in reports],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{report_id}",
    response_model=ReportResponse,
    summary="Get my report details",
    description="Retrieve a single report owned by the authenticated farmer.",
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report not found."},
        503: {"model": ErrorResponse, "description": "Service temporarily unavailable."},
    },
)
def get_my_report(
    report_id: UUID,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> ReportResponse:
    try:
        report = get_farmer_report(session, report_id=report_id, user_id=user.id)
    except ReportNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Report temporarily unavailable.",
        ) from None
    return _to_report_response(report)


@router.post(
    "/{report_id}/image",
    response_model=ReportImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload crop photograph for a report",
    description=(
        "Upload a validated JPEG, PNG, or WebP photograph to an owned report. "
        "Supports multipart/form-data or direct image/* binary body."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report not found."},
        409: {"model": ErrorResponse, "description": "Report already has an uploaded image."},
        413: {"model": ErrorResponse, "description": "Uploaded image exceeds size limit."},
        415: {"model": ErrorResponse, "description": "Unsupported image media type."},
        422: {"model": ErrorResponse, "description": "Invalid or corrupt image payload."},
        503: {"model": ErrorResponse, "description": "Storage or database unavailable."},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {"file": {"type": "string", "format": "binary"}},
                        "required": ["file"],
                    }
                },
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/png": {"schema": {"type": "string", "format": "binary"}},
                "image/webp": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def upload_report_image(
    report_id: UUID,
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> ReportImageUploadResponse:
    storage = _get_storage(request)
    storage_settings = _get_storage_settings(request)

    # Verify report ownership and non-existence of prior image before buffering large payloads.
    try:
        existing_report = get_farmer_report(session, report_id=report_id, user_id=user.id)
    except ReportNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Report temporarily unavailable.",
        ) from None
    if existing_report.image_storage_key is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report already has an uploaded image.",
        )

    raw_content_type = request.headers.get("content-type", "")
    is_multipart = normalize_media_type(raw_content_type) == "multipart/form-data"
    body_limit = storage_settings.max_upload_bytes + (
        _MULTIPART_OVERHEAD_BYTES if is_multipart else 0
    )
    raw_body = await _read_bounded_body(request, body_limit)
    image_bytes, claimed_mime = _extract_upload_payload(
        raw_content_type=raw_content_type,
        raw_body=raw_body,
        x_filename=request.headers.get("x-filename"),
    )

    try:
        validated = validate_image_upload(
            image_bytes,
            claimed_content_type=claimed_mime,
            max_bytes=storage_settings.max_upload_bytes,
        )
    except ImageTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)
        ) from None
    except UnsupportedImageMediaTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        ) from None
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None

    try:
        attach_report_image(
            session,
            storage=storage,
            report_id=report_id,
            user_id=user.id,
            validated_image=validated,
            image_bytes=image_bytes,
        )
    except ReportNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except ReportImageAlreadyExists as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except (StorageError, SQLAlchemyError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to store report image.",
        ) from None

    return ReportImageUploadResponse(
        report_id=report_id,
        content_type=validated.content_type,
        size_bytes=validated.size_bytes,
        width=validated.width,
        height=validated.height,
    )


@router.get(
    "/{report_id}/image",
    summary="Retrieve owned report photograph",
    description="Return raw image bytes for an owned report without exposing storage paths.",
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report or image not found."},
        503: {"model": ErrorResponse, "description": "Storage or database unavailable."},
    },
)
def get_my_report_image(
    report_id: UUID,
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    storage = _get_storage(request)
    try:
        image_bytes, media_type = get_farmer_report_image(
            session, storage=storage, report_id=report_id, user_id=user.id
        )
    except (ReportNotFound, ReportImageNotFound) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except (StorageError, InvalidImageError, SQLAlchemyError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve report image.",
        ) from None
    return Response(
        content=image_bytes,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch(
    "/{report_id}/crop",
    response_model=ReportResponse,
    summary="Update selected crop on an owned report",
    description=(
        "Update the crop on an owned report (for example, confirming a model-detected crop)."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report or crop not found."},
        422: {"model": ErrorResponse, "description": "Invalid crop selection."},
        503: {"model": ErrorResponse, "description": "Database unavailable."},
    },
)
def update_my_report_crop(
    report_id: UUID,
    payload: ReportCropUpdateRequest,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> ReportResponse:
    try:
        report = update_report_crop(
            session,
            report_id=report_id,
            user_id=user.id,
            crop_id=payload.crop_id,
        )
    except (ReportNotFound, CropNotFound) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except InvalidCropSelection as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to update report crop.",
        ) from None
    return _to_report_response(report)
